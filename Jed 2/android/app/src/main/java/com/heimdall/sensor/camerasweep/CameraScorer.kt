package com.heimdall.sensor.camerasweep

import com.heimdall.sensor.camerasweep.CameraSignatures as Sig

/**
 * Turns raw findings into a 0..100 compound score plus a transparent, human-readable list of
 * every signal that contributed (§2.6). Compound, capped at 100. All logic is pure so it is
 * trivially testable and lives in one place.
 */
object CameraScorer {

    /** Score a network host from its merged findings. */
    fun scoreHost(h: HostFindings): ScoredCandidate {
        var score = 0
        val signals = mutableListOf<String>()
        var label: String? = null

        val rtsp = h.openPorts.intersect(Sig.RTSP_PORTS)
        if (rtsp.isNotEmpty()) {
            score += Sig.W_RTSP_PORT
            signals += "RTSP port ${rtsp.joinToString()} open (+${Sig.W_RTSP_PORT})"
        }

        val dvr = h.openPorts.intersect(Sig.DVR_PROPRIETARY_PORTS)
        if (dvr.isNotEmpty()) {
            score += Sig.W_DVR_PORT
            signals += "DVR/NVR proprietary port ${dvr.joinToString()} open (+${Sig.W_DVR_PORT})"
        }

        val otherPorts = h.openPorts - Sig.RTSP_PORTS - Sig.DVR_PROPRIETARY_PORTS
        if (otherPorts.isNotEmpty()) signals += "Other open ports: ${otherPorts.joinToString()}"

        // mDNS is only ever attached when already camera-typical (see MdnsDiscovery filter).
        h.mdns?.let {
            score += Sig.W_MDNS_SSDP
            signals += "mDNS camera service: $it (+${Sig.W_MDNS_SSDP})"
            label = label ?: (Sig.matchVendor(it) ?: it)
        }

        h.ssdpServer?.let { server ->
            if (Sig.looksCameraTypical(server)) {
                score += Sig.W_MDNS_SSDP
                signals += "SSDP camera SERVER: ${trim(server)} (+${Sig.W_MDNS_SSDP})"
                label = label ?: Sig.matchVendor(server)
            } else {
                signals += "SSDP SERVER: ${trim(server)}"
            }
        }

        // Banner vendor/model string (+40, once — banners are corroborating, not additive per port).
        val bannerText = listOfNotNull(h.httpBanner, h.rtspServer, h.hostname).joinToString("  ")
        Sig.matchVendor(bannerText)?.let { vendor ->
            score += Sig.W_BANNER_VENDOR
            signals += "Banner vendor/model match: $vendor (+${Sig.W_BANNER_VENDOR})"
            label = label ?: vendor
        }
        h.httpBanner?.let { signals += "HTTP: ${trim(it)}" }
        h.rtspServer?.let { signals += "RTSP Server: ${trim(it)}" }
        h.hostname?.let { signals += "Hostname: $it" }

        // OUI: best-effort only; MAC of other hosts is effectively unavailable on modern Android,
        // so scoring is fully functional without it (§correction 2).
        h.ouiVendor?.let {
            score += Sig.W_OUI_VENDOR
            signals += "MAC OUI camera vendor: $it (+${Sig.W_OUI_VENDOR})"
            label = label ?: it
        }

        return ScoredCandidate(score.coerceAtMost(Sig.SCORE_MAX), signals, label)
    }

    /** Score a BLE camera-vendor sighting — corroborating, deliberately below the LIKELY line. */
    fun scoreBle(match: BleCameraMatch, deviceName: String?): ScoredCandidate {
        val signals = mutableListOf("BLE camera-vendor advert: ${match.reason} (+${Sig.W_BLE_SIGHTING})")
        deviceName?.takeIf { it.isNotBlank() }?.let { signals += "Advertised name: $it" }
        return ScoredCandidate(Sig.W_BLE_SIGHTING, signals, match.vendor)
    }

    fun tier(score: Int): String = when {
        score >= Sig.SCORE_CONFIRMED -> "confirmed"
        score >= Sig.SCORE_LIKELY -> "likely"
        else -> "possible"
    }

    private fun trim(s: String, max: Int = 120): String =
        s.replace('\n', ' ').replace('\r', ' ').trim().let {
            if (it.length > max) it.take(max) + "…" else it
        }
}
