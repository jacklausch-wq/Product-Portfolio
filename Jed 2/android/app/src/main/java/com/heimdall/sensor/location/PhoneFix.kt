package com.heimdall.sensor.location

/** A single GPS fix used to stamp every captured signal. */
data class PhoneFix(
    val lat: Double,
    val lng: Double,
    val accuracyM: Float?,
    val timeMs: Long,
)
