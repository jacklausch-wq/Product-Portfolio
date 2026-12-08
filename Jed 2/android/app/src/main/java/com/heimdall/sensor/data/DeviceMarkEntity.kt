package com.heimdall.sensor.data

import androidx.room.Entity
import androidx.room.PrimaryKey

/**
 * A user classification for a nearby device identifier (MAC / advertised address).
 *  - MINE     : always excluded from follower detection and never alerts.
 *  - FLAGGED  : always highlighted and alerts sooner (relaxed follower thresholds).
 * Absence of a row means the device is unclassified.
 */
@Entity(tableName = "device_marks")
data class DeviceMarkEntity(
    @PrimaryKey val mac: String,
    val mark: String,   // "MINE" | "FLAGGED"
)
