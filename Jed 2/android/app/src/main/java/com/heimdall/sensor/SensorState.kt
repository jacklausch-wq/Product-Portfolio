package com.heimdall.sensor

import com.heimdall.sensor.location.PhoneFix
import com.heimdall.sensor.opendroneid.DroneDetection
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update

/** Result of the most recent upload attempt, surfaced on the Home screen. */
data class UploadStatus(
    val timeMs: Long,
    val success: Boolean,
    val message: String,
)

/**
 * App-wide, process-scoped hot state shared between the foreground service, the upload
 * worker and the Compose UI. Kept deliberately tiny; the durable data lives in Room.
 */
object SensorState {

    val running = MutableStateFlow(false)

    val phoneFix = MutableStateFlow<PhoneFix?>(null)

    private val _detections = MutableStateFlow<List<DroneDetection>>(emptyList())
    val detections: StateFlow<List<DroneDetection>> = _detections.asStateFlow()

    val lastUpload = MutableStateFlow<UploadStatus?>(null)

    /**
     * Epoch ms of the most recent drone detection (any radio). The foreground service reads this
     * to switch the Wi-Fi re-scan cadence into burst mode while a drone is actively being tracked.
     */
    @Volatile
    var lastDroneSeenMs: Long = 0L

    fun onDroneDetected(detection: DroneDetection) {
        lastDroneSeenMs = detection.detectedAtMs
        _detections.update { current ->
            // newest first, dedup by serial keeping the latest, cap the list
            (listOf(detection) + current.filterNot { it.serial == detection.serial }).take(50)
        }
    }

    fun clearDetections() {
        _detections.value = emptyList()
    }
}
