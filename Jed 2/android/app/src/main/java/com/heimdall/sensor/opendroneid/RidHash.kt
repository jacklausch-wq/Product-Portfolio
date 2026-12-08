package com.heimdall.sensor.opendroneid

import javax.crypto.Mac
import javax.crypto.spec.SecretKeySpec

/**
 * On-device pseudonymisation of Remote IDs. Every drone serial and operator ID is replaced by a
 * keyed hash BEFORE it is shown, stored, alerted on or uploaded, so raw RIDs never leave the
 * decoder ([DroneTracker] is the single choke point).
 *
 * MUST stay byte-for-byte identical to the desktop app's TypeScript implementation:
 *  - normalize = raw.trim(); already-hashed values (`^(?:[0-9A-Z]{4}|RID|OP)-[0-9a-f]{12}$`) pass through
 *  - hex12 = first 12 lowercase hex chars of HMAC-SHA256(key = "jed-rid-v1", msg = normalized.uppercase())
 *  - serial   -> "<mfr>-hex12" when the first 4 chars are a known CTA-2063-A manufacturer code
 *                (and length >= 5), else "RID-hex12". The code is non-identifying and keeps
 *                [DroneIntel.manufacturer] working on the hashed value.
 *  - operator -> "OP-hex12"
 */
object RidHash {

    private const val KEY = "jed-rid-v1"
    private val HASHED = Regex("^(?:[0-9A-Z]{4}|RID|OP)-[0-9a-f]{12}$")

    fun serial(raw: String): String {
        val normalized = raw.trim()
        if (HASHED.matches(normalized)) return normalized
        val upper = normalized.uppercase()
        val code = if (upper.length >= 5) upper.substring(0, 4) else null
        val prefix = if (code != null && DroneIntel.isManufacturerCode(code)) code else "RID"
        return "$prefix-${hex12(upper)}"
    }

    fun operator(raw: String): String {
        val normalized = raw.trim()
        if (HASHED.matches(normalized)) return normalized
        return "OP-${hex12(normalized.uppercase())}"
    }

    private fun hex12(upper: String): String {
        val mac = Mac.getInstance("HmacSHA256")
        mac.init(SecretKeySpec(KEY.toByteArray(Charsets.UTF_8), "HmacSHA256"))
        val digest = mac.doFinal(upper.toByteArray(Charsets.UTF_8))
        val sb = StringBuilder(12)
        for (i in 0 until 6) {
            val v = digest[i].toInt() and 0xFF
            sb.append(HEX[v ushr 4]).append(HEX[v and 0x0F])
        }
        return sb.toString()
    }

    private val HEX = "0123456789abcdef".toCharArray()
}
