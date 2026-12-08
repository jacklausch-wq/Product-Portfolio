package com.heimdall.sensor.opendroneid

import kotlin.math.atan2
import kotlin.math.cos
import kotlin.math.sin
import kotlin.math.sqrt

/**
 * Best-effort drone identity intelligence decoded from what Remote ID actually broadcasts.
 *
 * A CTA-2063-A serial number (Basic ID idType 1) is structured as:
 *   [4-char manufacturer code][1 hex length char][up to 15 alphanumeric serial chars]
 * The manufacturer code is registered per vendor, so the first four characters identify the
 * maker. Model is NOT part of the standard — vendors encode it opaquely in the serial tail —
 * so we only report what can be stated honestly: the manufacturer plus the broadcast
 * airframe class (ua_type). Do not add model tables here without a verified source.
 */
object DroneIntel {

    /** Registered CTA-2063-A manufacturer codes we can identify with confidence. */
    private val MFR_CODES = mapOf(
        "1581" to "DJI",
    )

    /** True when [code] is a registered manufacturer code (used by [RidHash] to keep the prefix). */
    fun isManufacturerCode(code: String): Boolean = MFR_CODES.containsKey(code)

    /**
     * Manufacturer from a CTA-2063-A serial, or null when unknown / not a serial-number id.
     * (A MAC-derived fallback id like "BLE:AA:BB…" never matches a 4-char code.)
     */
    fun manufacturer(serial: String?): String? {
        if (serial == null || serial.length < 5) return null
        return MFR_CODES[serial.substring(0, 4)]
    }

    /** "DJI Helicopter/Multirotor" / "Helicopter/Multirotor" — the truthful make+class line. */
    fun makeLine(serial: String?, uaType: String?): String {
        val make = manufacturer(serial)
        val cls = uaType?.takeIf { it.isNotBlank() && it != "None" } ?: "Unknown airframe"
        return if (make != null) "$make $cls" else cls
    }

    // ---- Geometry helpers shared by the alert + UI layers ----

    /** Great-circle distance in meters. */
    fun distanceM(lat1: Double, lng1: Double, lat2: Double, lng2: Double): Double {
        val r = 6_371_000.0
        val dLat = Math.toRadians(lat2 - lat1)
        val dLng = Math.toRadians(lng2 - lng1)
        val a = sin(dLat / 2) * sin(dLat / 2) +
            cos(Math.toRadians(lat1)) * cos(Math.toRadians(lat2)) * sin(dLng / 2) * sin(dLng / 2)
        return 2 * r * atan2(sqrt(a), sqrt(1 - a))
    }

    /** Initial bearing (degrees 0..360) from point 1 toward point 2. */
    fun bearingDeg(lat1: Double, lng1: Double, lat2: Double, lng2: Double): Double {
        val phi1 = Math.toRadians(lat1)
        val phi2 = Math.toRadians(lat2)
        val dLng = Math.toRadians(lng2 - lng1)
        val y = sin(dLng) * cos(phi2)
        val x = cos(phi1) * sin(phi2) - sin(phi1) * cos(phi2) * cos(dLng)
        return (Math.toDegrees(atan2(y, x)) + 360.0) % 360.0
    }

    private val COMPASS_8 = arrayOf("N", "NE", "E", "SE", "S", "SW", "W", "NW")

    /** 8-point compass word for a bearing. */
    fun compass(bearing: Double): String = COMPASS_8[((bearing + 22.5) / 45.0).toInt() % 8]

    /** "320 m" / "1.4 km". */
    fun formatDistance(m: Double): String =
        if (m < 1000) "${m.toInt()} m" else "%.1f km".format(m / 1000.0)

    /**
     * ODID Location "Direction" is the aircraft's TRACK over ground (direction of travel),
     * 0..359; 361 is the "unknown" sentinel. It is not camera/gimbal yaw — Remote ID does not
     * broadcast that — but a moving multirotor generally flies nose-forward, so track is the
     * best available proxy for where it is pointed.
     */
    fun validHeading(headingDeg: Double?): Double? =
        headingDeg?.takeIf { !it.isNaN() && it in 0.0..359.9 }

    /** "moving S (187°)" or null when the drone isn't broadcasting a usable track. */
    fun headingLine(headingDeg: Double?, speedMps: Double?): String? {
        val h = validHeading(headingDeg) ?: return null
        val speed = speedMps?.takeIf { !it.isNaN() } ?: 0.0
        return if (speed < 0.3) "hovering, last track ${compass(h)} (${h.toInt()}°)"
        else "moving ${compass(h)} (${h.toInt()}°)"
    }
}
