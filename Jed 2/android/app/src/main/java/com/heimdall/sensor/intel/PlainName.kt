package com.heimdall.sensor.intel

import com.heimdall.sensor.opendroneid.OpenDroneIdParser

/**
 * Turns a BLE advertisement into short, human-readable text ("plain speak") so the UI and
 * follower alerts can say "Apple earbuds" or "Tile tracker" instead of a bare MAC.
 *
 * Strategy: walk the advertisement's AD structures (reusing [OpenDroneIdParser.forEachAdStructure]),
 * find the Manufacturer-Specific Data structure (AD type 0xFF). Its first two bytes are the
 * Bluetooth SIG company identifier (little-endian). We map the company id to a vendor and, for
 * Apple, further inspect the Continuity message type to name the category. Falls back to the
 * advertised device name, then to a generic label.
 */
object PlainName {

    const val UNKNOWN = "Unknown Bluetooth device"

    private const val AD_TYPE_MANUFACTURER_SPECIFIC = 0xFF
    private const val COMPANY_APPLE = 0x004C

    /** Bluetooth SIG company id (LE) -> human vendor name. */
    private val COMPANY: Map<Int, String> = mapOf(
        0x004C to "Apple",
        0x0075 to "Samsung",
        0x00E0 to "Google",
        0x0006 to "Microsoft",
        0x009E to "Bose",
        0x0157 to "Tile",
        0x0087 to "Garmin",
        0x00BB to "Fitbit",
        0x0171 to "Amazon",
        0x05A7 to "Sonos",
        // ~20 more commonly-seen advertisers
        0x0001 to "Nokia",
        0x0002 to "Intel",
        0x000F to "Broadcom",
        0x0059 to "Nordic",
        0x004F to "Logitech",
        0x0131 to "Cypress",
        0x0085 to "Bluegiga",
        0x0154 to "Sony",
        0x00C4 to "LG",
        0x0180 to "Xiaomi",
        0x038F to "Xiaomi",
        0x01D1 to "GoPro",
        0x00D2 to "Plantronics",
        0x03DA to "Jabra",
        0x004D to "Qualcomm",
        0x0110 to "Roku",
        0x0118 to "Whoop",
        0x0181 to "Anker",
        0x0A12 to "OnePlus",
        0x0072 to "Polar",
        0x0499 to "Ruuvi",
    )

    /** Default noun for a vendor when we can't identify the specific product category. */
    private val VENDOR_NOUN: Map<String, String> = mapOf(
        "Samsung" to "phone",
        "Tile" to "tracker",
        "Garmin" to "watch",
        "Fitbit" to "band",
        "Bose" to "headphones",
        "Sonos" to "speaker",
        "Jabra" to "headset",
        "Plantronics" to "headset",
        "Polar" to "watch",
        "Whoop" to "band",
        "GoPro" to "camera",
        "Roku" to "media player",
    )

    /**
     * Derive a plain name from raw advertisement bytes ([ScanRecord.getBytes]) with an optional
     * advertised device [fallbackName].
     */
    fun fromAdvBytes(adv: ByteArray?, fallbackName: String?): String {
        if (adv != null && adv.isNotEmpty()) {
            var result: String? = null
            OpenDroneIdParser.forEachAdStructure(adv) { adType, data ->
                if (result == null && adType == AD_TYPE_MANUFACTURER_SPECIFIC && data.size >= 2) {
                    val company = (data[0].toInt() and 0xFF) or ((data[1].toInt() and 0xFF) shl 8)
                    describe(company, data)?.let { result = it }
                }
            }
            result?.let { return it }
        }
        val name = fallbackName?.trim()
        return if (!name.isNullOrBlank()) name else UNKNOWN
    }

    /** [msd] is the manufacturer-specific data block: [companyLo, companyHi, payload…]. */
    private fun describe(company: Int, msd: ByteArray): String? {
        if (company == COMPANY_APPLE) {
            // Apple Continuity: msd[2] is the message type (payload byte after the company id).
            val msgType = if (msd.size >= 3) msd[2].toInt() and 0xFF else -1
            return "Apple ${appleCategory(msgType)}"
        }
        val vendor = COMPANY[company] ?: return null
        return "$vendor ${VENDOR_NOUN[vendor] ?: "device"}"
    }

    /** Apple Continuity message type -> product category. */
    private fun appleCategory(msgType: Int): String = when (msgType) {
        0x07 -> "earbuds"                 // Proximity Pairing (AirPods et al.)
        0x10, 0x05, 0x0C -> "iPhone/iPad" // Nearby / AirDrop / Handoff activity
        0x12 -> "AirTag/Find My"          // Find My network broadcast
        else -> "device"
    }
}
