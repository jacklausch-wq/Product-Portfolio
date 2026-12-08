package com.heimdall.sensor.opendroneid

import java.nio.charset.StandardCharsets

/**
 * Real ASTM F3411 / OpenDroneID **Bluetooth 4 Legacy Advertising** decoder.
 *
 * Wire format decoded here (from `ScanRecord.getBytes()`):
 *
 *   AD structures, each: `len | adType | data...`
 *     adType 0x16 = Service Data - 16-bit UUID
 *       `uuid_lo, uuid_hi`  little-endian; ODID uses 0xFFFA
 *       `0x0D`              ODID AD application code
 *       `msg counter`       1 byte, increments per frame
 *       `ODID message`      25 bytes  (or a Message Pack, header type 0xF)
 *
 * Each 25-byte message: byte0 = (MessageType << 4) | ProtocolVersion; bytes 1..24 = body.
 *
 * Coverage implemented: Basic ID (0x0), Location/Vector (0x1), System (0x4),
 * Self-ID (0x3), Operator-ID (0x5), and Message Pack (0xF) containers. AUTH (0x2)
 * is surfaced as a [RawOdidMessage] but not fully decoded.
 *
 * ── DROP-IN POINT FOR FULL COVERAGE ─────────────────────────────────────────────
 * For Bluetooth 5 Long Range / Extended Advertising, Wi-Fi NAN, Wi-Fi Beacon, and
 * Authentication message reassembly, port the reference implementation from
 * https://github.com/opendroneid/receiver-android  (module `Constants.java`,
 * `OpenDroneIdParser.java`). Its `parseData()` handles the additional transports and
 * the multi-page AUTH message assembly; swap it in here behind [parseAdvertisement]
 * without touching the rest of the app — callers only depend on the returned
 * List<OdidMessage>.
 */
object OpenDroneIdParser {

    private const val AD_TYPE_SERVICE_DATA_16 = 0x16
    private const val ODID_SERVICE_UUID = 0xFFFA
    private const val ODID_APP_CODE = 0x0D
    const val ODID_MESSAGE_SIZE = 25

    // OpenDroneID / ASD-STAN Wi-Fi Beacon vendor-specific IE: OUI 0xFA-0B-BC, vendor type 0x0D.
    private const val WIFI_OUI_0 = 0xFA
    private const val WIFI_OUI_1 = 0x0B
    private const val WIFI_OUI_2 = 0xBC
    private const val WIFI_VENDOR_TYPE = 0x0D

    /**
     * Parse a full BLE advertisement byte array. Returns the decoded ODID messages, or an
     * empty list when the advert carries no OpenDroneID service data (the common case).
     */
    fun parseAdvertisement(adv: ByteArray?): List<OdidMessage> {
        if (adv == null || adv.isEmpty()) return emptyList()
        var i = 0
        while (i < adv.size) {
            val len = adv[i].toInt() and 0xFF
            if (len == 0) break                       // end of AD structures
            if (i + len >= adv.size) break            // malformed / truncated
            val adType = adv[i + 1].toInt() and 0xFF
            val dataStart = i + 2
            val dataLen = len - 1                     // len counts adType + data

            if (adType == AD_TYPE_SERVICE_DATA_16 && dataLen >= 3) {
                val uuid = (adv[dataStart].toInt() and 0xFF) or
                    ((adv[dataStart + 1].toInt() and 0xFF) shl 8) // little-endian
                if (uuid == ODID_SERVICE_UUID &&
                    (adv[dataStart + 2].toInt() and 0xFF) == ODID_APP_CODE
                ) {
                    // Service-data body after UUID + app code: [msg counter][message(s)...]
                    val bodyStart = dataStart + 3
                    val bodyEnd = dataStart + dataLen        // exclusive
                    return decodeServiceData(adv, bodyStart, bodyEnd)
                }
            }
            i += len + 1                              // advance past this AD structure
        }
        return emptyList()
    }

    /**
     * Convenience path when the caller already extracted the service data for UUID 0xFFFA
     * via `ScanRecord.getServiceData(ParcelUuid)` — that array begins at the app code byte.
     */
    fun parseServiceData(serviceData: ByteArray?): List<OdidMessage> {
        if (serviceData == null || serviceData.size < 2) return emptyList()
        if ((serviceData[0].toInt() and 0xFF) != ODID_APP_CODE) return emptyList()
        return decodeServiceData(serviceData, 1, serviceData.size)
    }

    /**
     * P2 — Wi-Fi **Beacon** Remote ID path. [ieBody] is the payload of a Wi-Fi
     * vendor-specific Information Element (element ID 221), i.e. the bytes *after* the
     * IE id + length, starting at the 3-byte OUI. For OpenDroneID the layout is:
     *
     *   `FA 0B BC`  OUI (ASD-STAN / OpenDroneID)
     *   `0D`        vendor-specific OUI type
     *   `<counter>` 1-byte message counter
     *   `<message pack>`  a standard ODID Message Pack (header 0xF, size, count, messages…)
     *
     * Everything after the 4-byte OUI+type header is identical to the BLE service-data body,
     * so we reuse [decodeServiceData] (which skips the counter and walks the pack).
     *
     * NOTE: Wi-Fi NAN (WifiAwareManager) Remote ID is NOT handled here — it requires an active
     * NAN subscribe session and is impractical from a passive scanner. See
     * opendroneid/opendroneid-core-c and opendroneid/receiver-android for the NAN transport.
     */
    fun parseWifiVendorIe(ieBody: ByteArray?): List<OdidMessage> {
        if (ieBody == null || ieBody.size < 6) return emptyList()
        if ((ieBody[0].toInt() and 0xFF) != WIFI_OUI_0 ||
            (ieBody[1].toInt() and 0xFF) != WIFI_OUI_1 ||
            (ieBody[2].toInt() and 0xFF) != WIFI_OUI_2 ||
            (ieBody[3].toInt() and 0xFF) != WIFI_VENDOR_TYPE
        ) {
            return emptyList()
        }
        // index 4 = message counter; decodeServiceData skips it and decodes the pack that follows.
        return decodeServiceData(ieBody, 4, ieBody.size)
    }

    /**
     * Walk the AD structures of a raw advertisement (`len | adType | data…`), invoking [block]
     * with each structure's AD type and a copy of its data bytes. Shared by the ODID decode
     * and by the plain-name manufacturer-data lookup so both use one battle-tested walker.
     */
    fun forEachAdStructure(adv: ByteArray, block: (adType: Int, data: ByteArray) -> Unit) {
        var i = 0
        while (i < adv.size) {
            val len = adv[i].toInt() and 0xFF
            if (len == 0) break                       // end of AD structures
            if (i + len >= adv.size) break            // malformed / truncated
            val adType = adv[i + 1].toInt() and 0xFF
            val dataStart = i + 2
            val dataLen = len - 1                     // len counts adType + data
            block(adType, adv.copyOfRange(dataStart, dataStart + dataLen))
            i += len + 1
        }
    }

    /** [from] points at the message counter byte; messages follow. */
    private fun decodeServiceData(buf: ByteArray, from: Int, endExclusive: Int): List<OdidMessage> {
        // Skip the 1-byte message counter.
        val msgStart = from + 1
        if (msgStart + ODID_MESSAGE_SIZE > endExclusive) return emptyList()
        return decodeMessagesAt(buf, msgStart, endExclusive)
    }

    /** Decode one message at [offset]; recurses into Message Packs. */
    private fun decodeMessagesAt(buf: ByteArray, offset: Int, endExclusive: Int): List<OdidMessage> {
        if (offset + ODID_MESSAGE_SIZE > endExclusive) return emptyList()
        val header = buf[offset].toInt() and 0xFF
        val typeCode = (header and 0xF0) ushr 4
        val type = OdidMessageType.from(typeCode)

        if (type == OdidMessageType.MESSAGE_PACK) {
            return decodeMessagePack(buf, offset, endExclusive)
        }
        val body = buf.copyOfRange(offset + 1, offset + ODID_MESSAGE_SIZE)
        val msg = decodeSingle(type, body) ?: return emptyList()
        return listOf(msg)
    }

    /**
     * Message Pack (type 0xF): header, `message size`, `message count N`, then N*size bytes.
     */
    private fun decodeMessagePack(buf: ByteArray, offset: Int, endExclusive: Int): List<OdidMessage> {
        val msgSize = buf[offset + 1].toInt() and 0xFF
        val msgCount = buf[offset + 2].toInt() and 0xFF
        if (msgSize != ODID_MESSAGE_SIZE || msgCount == 0 || msgCount > 9) return emptyList()

        val out = ArrayList<OdidMessage>(msgCount)
        var p = offset + 3
        repeat(msgCount) {
            if (p + ODID_MESSAGE_SIZE > endExclusive) return@repeat
            val header = buf[p].toInt() and 0xFF
            val type = OdidMessageType.from((header and 0xF0) ushr 4)
            val body = buf.copyOfRange(p + 1, p + ODID_MESSAGE_SIZE)
            decodeSingle(type, body)?.let { out.add(it) }
            p += ODID_MESSAGE_SIZE
        }
        return out
    }

    /** [body] is the 24-byte payload (message minus its header byte). */
    private fun decodeSingle(type: OdidMessageType, body: ByteArray): OdidMessage? =
        when (type) {
            OdidMessageType.BASIC_ID -> decodeBasicId(body)
            OdidMessageType.LOCATION -> decodeLocation(body)
            OdidMessageType.SYSTEM -> decodeSystem(body)
            OdidMessageType.SELF_ID -> decodeSelfId(body)
            OdidMessageType.OPERATOR_ID -> decodeOperatorId(body)
            OdidMessageType.AUTH -> RawOdidMessage(type, body.copyOf())
            else -> null
        }

    // ── Message decoders ────────────────────────────────────────────────────────

    private fun decodeBasicId(b: ByteArray): BasicIdMessage {
        val idType = (b[0].toInt() and 0xF0) ushr 4
        val uaType = b[0].toInt() and 0x0F
        val uasId = asciiOf(b, 1, 20)                 // 20-byte UAS ID field
        return BasicIdMessage(OdidIdType.from(idType), OdidUaType.from(uaType), uasId)
    }

    private fun decodeLocation(b: ByteArray): LocationMessage {
        val status = (b[0].toInt() and 0xF0) ushr 4
        val heightType = (b[0].toInt() and 0x04) ushr 2
        val ewSegment = (b[0].toInt() and 0x02) ushr 1
        val speedMult = b[0].toInt() and 0x01

        val dirRaw = b[1].toInt() and 0xFF
        val direction = when {
            dirRaw > 179 && ewSegment == 0 -> ODID_UNKNOWN
            ewSegment == 1 -> (dirRaw + 180).toDouble()
            else -> dirRaw.toDouble()
        }

        val speedRaw = b[2].toInt() and 0xFF
        // Encoded per ODID: multiplier 0 -> *0.25; multiplier 1 -> *0.75 + 255*0.25.
        val speedH = if (speedMult == 0) speedRaw * 0.25 else speedRaw * 0.75 + 255 * 0.25
        val speedV = b[3].toInt() * 0.5              // signed int8, 0.5 m/s per step

        val lat = i32le(b, 4) * 1e-7
        val lng = i32le(b, 8) * 1e-7

        val pressureAlt = u16le(b, 12) * 0.5 - 1000.0
        val geoAlt = u16le(b, 14) * 0.5 - 1000.0
        val height = u16le(b, 16) * 0.5 - 1000.0
        // b[18] = vert/horiz accuracy, b[19] = baro/speed accuracy (nibbles) — omitted.
        val timestamp = u16le(b, 20)                 // tenths of a second since the hour
        // b[22] = timestamp accuracy, b[23] = reserved.

        return LocationMessage(
            operationalStatus = status,
            heightType = heightType,
            directionDeg = direction,
            speedHorizontalMps = speedH,
            speedVerticalMps = speedV,
            latitude = lat,
            longitude = lng,
            pressureAltitudeM = pressureAlt,
            geodeticAltitudeM = geoAlt,
            heightAglM = height,
            timestampTenths = timestamp,
        )
    }

    private fun decodeSystem(b: ByteArray): SystemMessage {
        val flags = b[0].toInt() and 0xFF
        val opLocType = flags and 0x03
        val classType = (flags and 0x1C) ushr 2
        val opLat = i32le(b, 1) * 1e-7
        val opLng = i32le(b, 5) * 1e-7
        val areaCount = u16le(b, 9)
        val areaRadius = (b[11].toInt() and 0xFF) * 10
        // b[12..13] area ceiling, b[14..15] area floor, b[16] UA classification.
        val opAltGeo = u16le(b, 17) * 0.5 - 1000.0
        // b[19..22] timestamp (u32 seconds since 2019-01-01), b[23] reserved.
        return SystemMessage(
            operatorLocationType = opLocType,
            classificationType = classType,
            operatorLatitude = opLat,
            operatorLongitude = opLng,
            areaCount = areaCount,
            areaRadiusM = areaRadius,
            operatorAltitudeGeoM = opAltGeo,
        )
    }

    private fun decodeSelfId(b: ByteArray): SelfIdMessage {
        val descType = b[0].toInt() and 0xFF
        val desc = asciiOf(b, 1, 23)
        return SelfIdMessage(descType, desc)
    }

    private fun decodeOperatorId(b: ByteArray): OperatorIdMessage {
        val idType = b[0].toInt() and 0xFF
        val id = asciiOf(b, 1, 20)
        return OperatorIdMessage(idType, id)
    }

    // ── Little-endian / string helpers ──────────────────────────────────────────

    private fun i32le(b: ByteArray, o: Int): Int =
        (b[o].toInt() and 0xFF) or
            ((b[o + 1].toInt() and 0xFF) shl 8) or
            ((b[o + 2].toInt() and 0xFF) shl 16) or
            ((b[o + 3].toInt() and 0xFF) shl 24)

    private fun u16le(b: ByteArray, o: Int): Int =
        (b[o].toInt() and 0xFF) or ((b[o + 1].toInt() and 0xFF) shl 8)

    /** ASCII, null-padded fixed-length field -> trimmed String. */
    private fun asciiOf(b: ByteArray, offset: Int, length: Int): String {
        val end = minOf(offset + length, b.size)
        var realEnd = end
        for (k in offset until end) {
            if (b[k].toInt() == 0) { realEnd = k; break }
        }
        if (realEnd <= offset) return ""
        // These bytes come from ANY nearby transmitter (untrusted). Keep only printable
        // ASCII so injected control chars/newlines can't spoof or garble notification text.
        return String(b, offset, realEnd - offset, StandardCharsets.US_ASCII)
            .filter { it.code in 0x20..0x7E }
            .trim()
    }
}
