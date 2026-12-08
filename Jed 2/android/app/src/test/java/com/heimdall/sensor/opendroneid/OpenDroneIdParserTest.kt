package com.heimdall.sensor.opendroneid

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Validates the ASTM F3411 / OpenDroneID Bluetooth-4-Legacy byte offsets against
 * synthetically-encoded adverts, and the multi-frame merge in [DroneTracker].
 */
class OpenDroneIdParserTest {

    // ── Encoding helpers ────────────────────────────────────────────────────────

    /** Wrap a 25-byte ODID message in a BT4-Legacy Service Data (0xFFFA) AD structure. */
    private fun advert(message: ByteArray): ByteArray {
        require(message.size == 25)
        val len = 1 + 2 + 1 + 1 + 25 // adType + uuid + appcode + counter + message
        return byteArrayOf(
            len.toByte(),
            0x16,                 // AD type: Service Data - 16-bit UUID
            0xFA.toByte(), 0xFF.toByte(), // UUID 0xFFFA, little-endian
            0x0D,                 // ODID application code
            0x00,                 // message counter
        ) + message
    }

    private fun putI32LE(buf: ByteArray, offset: Int, v: Int) {
        buf[offset] = (v and 0xFF).toByte()
        buf[offset + 1] = ((v shr 8) and 0xFF).toByte()
        buf[offset + 2] = ((v shr 16) and 0xFF).toByte()
        buf[offset + 3] = ((v shr 24) and 0xFF).toByte()
    }

    private fun putU16LE(buf: ByteArray, offset: Int, v: Int) {
        buf[offset] = (v and 0xFF).toByte()
        buf[offset + 1] = ((v shr 8) and 0xFF).toByte()
    }

    private fun basicIdMessage(serial: String, idType: Int, uaType: Int): ByteArray {
        val m = ByteArray(25)
        m[0] = (0x0 shl 4).toByte()                 // type 0, protocol 0
        m[1] = ((idType shl 4) or uaType).toByte()
        val bytes = serial.toByteArray(Charsets.US_ASCII)
        for (i in bytes.indices) if (i < 20) m[2 + i] = bytes[i]
        return m
    }

    private fun locationMessage(lat: Double, lng: Double, altM: Double): ByteArray {
        val m = ByteArray(25)
        m[0] = (0x1 shl 4).toByte()                 // type 1
        // status=2 (airborne), ewSegment=1 (so direction += 180), speedMult=0
        m[1] = (0x20 or 0x02).toByte()
        m[2] = 91                                   // direction raw -> 91 + 180 = 271 deg
        m[3] = 50                                   // speed raw -> 50 * 0.25 = 12.5 m/s
        m[4] = 0                                     // vertical speed
        putI32LE(m, 5, Math.round(lat * 1e7).toInt())
        putI32LE(m, 9, Math.round(lng * 1e7).toInt())
        val altRaw = Math.round((altM + 1000.0) / 0.5).toInt()
        putU16LE(m, 13, altRaw)                     // pressure altitude
        putU16LE(m, 15, altRaw)                     // geodetic altitude
        return m
    }

    private fun systemMessage(opLat: Double, opLng: Double): ByteArray {
        val m = ByteArray(25)
        m[0] = (0x4 shl 4).toByte()                 // type 4
        m[1] = 0x01                                 // operator location type = LiveGNSS
        putI32LE(m, 2, Math.round(opLat * 1e7).toInt())
        putI32LE(m, 6, Math.round(opLng * 1e7).toInt())
        return m
    }

    // ── Tests ───────────────────────────────────────────────────────────────────

    @Test
    fun decodesBasicId() {
        val msgs = OpenDroneIdParser.parseAdvertisement(
            advert(basicIdMessage("RID-DRONE-8839X", idType = 1, uaType = 2)),
        )
        assertEquals(1, msgs.size)
        val b = msgs[0] as BasicIdMessage
        assertEquals("RID-DRONE-8839X", b.uasId)
        assertEquals(OdidIdType.SERIAL_NUMBER, b.idType)
        assertEquals(OdidUaType.HELICOPTER_MULTIROTOR, b.uaType)
    }

    @Test
    fun decodesLocationLatLngHeadingSpeed() {
        val msgs = OpenDroneIdParser.parseAdvertisement(
            advert(locationMessage(37.7755, -122.4190, 73.0)),
        )
        val loc = msgs[0] as LocationMessage
        assertEquals(37.7755, loc.latitude, 1e-6)
        assertEquals(-122.4190, loc.longitude, 1e-6)
        assertEquals(271.0, loc.directionDeg, 0.001)
        assertEquals(12.5, loc.speedHorizontalMps, 0.001)
        assertEquals(73.0, loc.geodeticAltitudeM, 0.5)
        assertTrue(loc.hasValidPosition)
    }

    @Test
    fun ignoresNonOdidAdvert() {
        // A plain "complete local name" AD structure, no 0xFFFA service data.
        val advert = byteArrayOf(0x05, 0x09, 'T'.code.toByte(), 'e'.code.toByte(), 's'.code.toByte(), 't'.code.toByte())
        assertTrue(OpenDroneIdParser.parseAdvertisement(advert).isEmpty())
    }

    @Test
    fun trackerMergesFramesIntoDetectionWithPilot() {
        val tracker = DroneTracker()
        val mac = "AA:BB:CC:DD:EE:FF"

        // Frame 1: Basic ID only -> not yet plottable.
        val d1 = tracker.onMessages(
            mac, -55,
            OpenDroneIdParser.parseAdvertisement(advert(basicIdMessage("RID-DRONE-8839X", 1, 2))),
        )
        assertNull(d1)

        // Frame 2: Location -> detection appears (serial carried over, no pilot yet).
        val d2 = tracker.onMessages(
            mac, -55,
            OpenDroneIdParser.parseAdvertisement(advert(locationMessage(37.7755, -122.4190, 73.0))),
        )
        assertNotNull(d2)
        // Serial is hashed on-device at the DroneTracker choke point — the raw RID never escapes.
        assertEquals(RidHash.serial("RID-DRONE-8839X"), d2!!.serial)
        assertTrue(d2.serial.matches(Regex("^RID-[0-9a-f]{12}$")))
        assertEquals("Helicopter/Multirotor", d2.uaType)
        assertEquals(37.7755, d2.droneLat, 1e-6)
        assertEquals(271.0, d2.headingDeg!!, 0.001)
        assertNull(d2.pilotLat)

        // Frame 3: System -> pilot location merged in.
        val d3 = tracker.onMessages(
            mac, -55,
            OpenDroneIdParser.parseAdvertisement(advert(systemMessage(37.7741, -122.4201))),
        )
        assertNotNull(d3)
        assertEquals(37.7741, d3!!.pilotLat!!, 1e-6)
        assertEquals(-122.4201, d3.pilotLng!!, 1e-6)
    }
}
