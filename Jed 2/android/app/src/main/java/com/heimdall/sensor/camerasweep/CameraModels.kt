package com.heimdall.sensor.camerasweep

/**
 * Everything the sweep layers learned about a single host on the current subnet. Layers merge
 * into one of these keyed by IP; [CameraScorer] turns it into a score + signal list.
 */
data class HostFindings(
    val ip: String,
    val openPorts: MutableSet<Int> = sortedSetOf(),
    /** camera-typical mDNS instance/type string, or null. */
    var mdns: String? = null,
    /** SSDP SERVER: header, or null (kept even when not camera-typical, for transparency). */
    var ssdpServer: String? = null,
    /** HTTP banner: "<title>" and/or Server header text captured from GET /. */
    var httpBanner: String? = null,
    /** RTSP OPTIONS Server: header. */
    var rtspServer: String? = null,
    /** Resolved hostname (mDNS / reverse), or null. */
    var hostname: String? = null,
    /** Best-effort OUI vendor from an ARP MAC — usually null on modern unprivileged Android. */
    var ouiVendor: String? = null,
)

/** Result of scoring a [HostFindings] (or a BLE sighting). */
data class ScoredCandidate(
    val score: Int,
    val signals: List<String>,
    val label: String?,
)

/** A BLE advertisement that matched a camera-vendor signature (§3). */
data class BleCameraMatch(
    val vendor: String,
    val reason: String,
)
