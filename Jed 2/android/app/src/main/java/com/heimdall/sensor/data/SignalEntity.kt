package com.heimdall.sensor.data

import androidx.room.ColumnInfo
import androidx.room.Entity
import androidx.room.Index
import androidx.room.PrimaryKey

/**
 * One buffered signal, mirroring the backend `SignalIn` ingest DTO 1:1.
 * Drone telemetry is flattened into the same row (nullable) — it is only populated
 * for `signalType == "DRONE"`, matching the nested `drone` object in the ingest JSON.
 *
 * Rows live here until a WorkManager upload receives HTTP 200. Non-drone rows are then
 * deleted; DRONE rows are instead flagged [synced] = true and RETAINED on device forever
 * (permanent local drone-detection history) — they are never re-uploaded.
 */
@Entity(
    tableName = "signals",
    indices = [Index("signalType"), Index("capturedAt"), Index("synced")],
)
data class SignalEntity(
    @PrimaryKey(autoGenerate = true)
    val id: Long = 0,

    // ---- core signal fields (map straight to SignalIn) ----
    val capturedAt: String,            // ISO 8601 UTC, e.g. "2026-07-07T21:29:00Z"
    val phoneLat: Double,
    val phoneLng: Double,
    val locationAccuracyM: Double?,
    val signalType: String,            // WIFI | BLE | CELL | DRONE
    val hardwareMac: String?,          // BSSID / MAC / Cell ID
    val entityName: String?,           // SSID / broadcast name
    val rssi: Int?,
    val frequencyMhz: Int?,

    @ColumnInfo(name = "rawPayload")
    val rawPayload: Map<String, Any?>?,  // serialized to JSON by Converters

    /**
     * Upload bookkeeping. Rows start unsynced (0); the uploader flags DRONE rows synced (1)
     * after a 200 so they persist locally forever instead of being deleted. Non-drone rows
     * are deleted on 200 and so are only ever seen as unsynced.
     */
    val synced: Boolean = false,

    // ---- optional nested drone telemetry (DRONE rows only) ----
    val droneSerial: String? = null,
    val droneLat: Double? = null,
    val droneLng: Double? = null,
    val altitudeM: Double? = null,     // geodetic (MSL) altitude
    val heightM: Double? = null,       // ODID Height — height off the reference plane (null if not broadcast)
    val heightAgl: Boolean? = null,    // true = above ground, false = above takeoff, null if no Height
    val pilotLat: Double? = null,
    val pilotLng: Double? = null,
    val speedMps: Double? = null,
    val headingDeg: Double? = null,
    val uaType: String? = null,
)
