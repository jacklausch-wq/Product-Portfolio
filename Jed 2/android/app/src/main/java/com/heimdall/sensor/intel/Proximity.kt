package com.heimdall.sensor.intel

/** Human proximity word derived from RSSI (no distance triangulation is possible). */
fun proximityWord(rssi: Int?): String = when {
    rssi == null -> "unknown"
    rssi > -55 -> "very close"
    rssi >= -75 -> "near"
    else -> "far"
}

/** Rough marker offset in metres by proximity bucket, used to un-stack map markers. */
fun proximityRadiusMeters(rssi: Int?): Double = when {
    rssi == null -> 60.0
    rssi > -55 -> 8.0
    rssi >= -75 -> 25.0
    else -> 60.0
}
