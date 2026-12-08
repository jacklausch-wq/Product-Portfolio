package com.heimdall.sensor.camerasweep

/**
 * SINGLE EDITABLE SOURCE OF TRUTH for every camera fingerprint the sweep uses: ports, vendor /
 * model strings, mDNS service types, hostname keywords and BLE-vendor signatures. Add a new
 * camera brand here and every layer (port sweep, banner scoring, mDNS/SSDP, BLE) picks it up.
 */
object CameraSignatures {

    // ── TCP ports probed per host during the connect sweep ────────────────────────────
    val PORTS: List<Int> = listOf(554, 8554, 80, 8080, 8000, 443, 37777, 34567, 9000, 5000)

    /** RTSP: an open port here is a strong camera signal on its own (+50). */
    val RTSP_PORTS: Set<Int> = setOf(554, 8554)

    /** DVR/NVR proprietary control ports (Dahua 37777, Xiongmai/HiSilicon 34567) — strong (+50). */
    val DVR_PROPRIETARY_PORTS: Set<Int> = setOf(37777, 34567)

    /** Ports we attempt a read-only HTTP banner grab on. */
    val HTTP_BANNER_PORTS: Set<Int> = setOf(80, 8080, 8000)

    // ── Vendor / model substrings (matched lowercased vs banners, hostnames, mDNS, SSDP) ─
    // NOTE: worth +40 when found in an HTTP/RTSP banner or a camera-typical mDNS/SSDP record.
    val VENDOR_STRINGS: List<String> = listOf(
        "hikvision", "ds-2cd", "dahua", "axis", "ezviz", "reolink", "amcrest",
        "wyze", "ring", "nest", "unifi", "ubiquiti", "tapo", "kasa", "tp-link",
        "eufy", "arlo", "blink", "foscam", "lorex", "swann", "vivotek", "geovision",
        "uniview", "annke", "sv3c", "trendnet", "dcs-", "d-link", "mobotix", "hanwha",
        "wisenet", "samsung techwin", "bosch", "panasonic", "ipela", "cp plus",
        "xiongmai", "netsurveillance", "hi3510", "goahead", "webs", "boa/",
        "ipcam", "ip camera", "netcam", "onvif", "rtsp/", "media server", "gstreamer",
        "nvr", "dvr", "doorbell",
    )

    /** Pretty display names for a few substrings (else the matched substring is shown). */
    val VENDOR_DISPLAY: Map<String, String> = mapOf(
        "ds-2cd" to "Hikvision",
        "dcs-" to "D-Link",
        "hi3510" to "HiSilicon IP cam",
        "netsurveillance" to "Xiongmai DVR",
        "xiongmai" to "Xiongmai DVR",
        "ipela" to "Sony IPELA",
        "wisenet" to "Hanwha Wisenet",
    )

    // ── mDNS ──────────────────────────────────────────────────────────────────────────
    /** Service types browsed via NsdManager. `_hap._tcp` is HomeKit (cameras & doorbells). */
    val MDNS_SERVICE_TYPES: List<String> = listOf("_rtsp._tcp", "_http._tcp", "_hap._tcp")

    /** A resolved/advertised hostname or mDNS instance containing any of these implies a camera. */
    val HOSTNAME_KEYWORDS: List<String> = listOf(
        "ipcam", "ip-cam", "dvr", "nvr", "cam", "camera", "doorbell",
        "reolink", "hikvision", "dahua", "amcrest", "ezviz", "wyze", "ring",
        "axis", "unifi", "protect", "tapo", "eufy", "arlo", "blink", "nest",
    )

    // ── BLE camera-vendor signatures (§3 — corroborating, weighted low) ─────────────────
    /** Advertised BLE local-name substrings that map to a camera vendor. */
    val BLE_NAME_KEYWORDS: List<String> = listOf(
        "ring", "wyze", "arlo", "blink", "ezviz", "tapo", "kasa",
        "eufy", "reolink", "nest cam", "tp-link", "amcrest", "hik",
    )

    /**
     * Bluetooth SIG company identifiers seen on camera-vendor gear. BEST-EFFORT: several of these
     * IDs (Amazon, Google) also cover non-camera products, which is exactly why a BLE hit is
     * scored low and never confident on its own. Add/curate freely.
     */
    val BLE_COMPANY_IDS: Map<Int, String> = mapOf(
        0x0171 to "Amazon (Ring/Blink)",
        0x00E0 to "Google (Nest)",
        0x0AAB to "Anker/eufy",
    )

    // ── Scoring weights (§2.6) ──────────────────────────────────────────────────────────
    const val W_RTSP_PORT = 50
    const val W_DVR_PORT = 50
    const val W_MDNS_SSDP = 40
    const val W_BANNER_VENDOR = 40
    const val W_OUI_VENDOR = 30
    const val W_BLE_SIGHTING = 25   // deliberately below LIKELY so BLE alone never confirms

    const val SCORE_LIKELY = 50
    const val SCORE_CONFIRMED = 80
    const val SCORE_MAX = 100

    /** Returns a vendor display name if [text] contains any known camera vendor/model string. */
    fun matchVendor(text: String?): String? {
        if (text.isNullOrBlank()) return null
        val lc = text.lowercase()
        val hit = VENDOR_STRINGS.firstOrNull { lc.contains(it) } ?: return null
        return VENDOR_DISPLAY[hit] ?: hit.replaceFirstChar { it.uppercase() }
    }

    /** True when a hostname / mDNS instance / SSDP server string looks camera-typical. */
    fun looksCameraTypical(text: String?): Boolean {
        if (text.isNullOrBlank()) return false
        val lc = text.lowercase()
        return matchVendor(lc) != null || HOSTNAME_KEYWORDS.any { lc.contains(it) }
    }
}
