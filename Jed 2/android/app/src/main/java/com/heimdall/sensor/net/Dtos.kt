package com.heimdall.sensor.net

import com.squareup.moshi.Json
import com.squareup.moshi.JsonClass

/**
 * Wire DTOs for POST /api/v1/ingest. Field names use @Json(name=...) to emit the exact
 * snake_case keys the FastAPI backend (Pydantic models.SignalIn / DroneIn) expects.
 * Keep these in lockstep with contract/openapi.yaml.
 */

@JsonClass(generateAdapter = true)
data class IngestBatchDto(
    @Json(name = "sensor") val sensor: SensorDto,
    @Json(name = "signals") val signals: List<SignalDto>,
)

@JsonClass(generateAdapter = true)
data class SensorDto(
    @Json(name = "sensor_id") val sensorId: String,
    @Json(name = "device_model") val deviceModel: String?,
    @Json(name = "label") val label: String?,
)

@JsonClass(generateAdapter = true)
data class SignalDto(
    @Json(name = "captured_at") val capturedAt: String,
    @Json(name = "phone_lat") val phoneLat: Double,
    @Json(name = "phone_lng") val phoneLng: Double,
    @Json(name = "location_accuracy_m") val locationAccuracyM: Double?,
    @Json(name = "signal_type") val signalType: String,
    @Json(name = "hardware_mac") val hardwareMac: String?,
    @Json(name = "entity_name") val entityName: String?,
    @Json(name = "rssi") val rssi: Int?,
    @Json(name = "frequency_mhz") val frequencyMhz: Int?,
    @Json(name = "raw_payload") val rawPayload: Map<String, Any?>?,
    @Json(name = "drone") val drone: DroneDto?,
)

@JsonClass(generateAdapter = true)
data class DroneDto(
    @Json(name = "drone_serial") val droneSerial: String,
    @Json(name = "drone_lat") val droneLat: Double,
    @Json(name = "drone_lng") val droneLng: Double,
    @Json(name = "altitude_m") val altitudeM: Double?,
    @Json(name = "height_m") val heightM: Double?,
    @Json(name = "height_agl") val heightAgl: Boolean?,
    @Json(name = "pilot_lat") val pilotLat: Double?,
    @Json(name = "pilot_lng") val pilotLng: Double?,
    @Json(name = "speed_mps") val speedMps: Double?,
    @Json(name = "heading_deg") val headingDeg: Double?,
    @Json(name = "ua_type") val uaType: String?,
)

@JsonClass(generateAdapter = true)
data class IngestResultDto(
    @Json(name = "accepted") val accepted: Int,
    @Json(name = "drone_detections") val droneDetections: Int,
)
