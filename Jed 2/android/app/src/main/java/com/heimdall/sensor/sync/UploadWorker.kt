package com.heimdall.sensor.sync

import android.content.Context
import android.util.Log
import androidx.work.CoroutineWorker
import androidx.work.WorkerParameters
import com.heimdall.sensor.SensorState
import com.heimdall.sensor.UploadStatus
import com.heimdall.sensor.config.SettingsStore
import com.heimdall.sensor.data.SignalEntity
import com.heimdall.sensor.data.SignalRepository
import com.heimdall.sensor.net.ApiClientFactory
import com.heimdall.sensor.net.DroneDto
import com.heimdall.sensor.net.IngestBatchDto
import com.heimdall.sensor.net.NetworkGate
import com.heimdall.sensor.net.SensorDto
import com.heimdall.sensor.net.SignalDto

/**
 * Batch uploader. Wi-Fi-only by default, with two-level enforcement:
 *   (a) scheduled with a matching network Constraint — see [UploadScheduler];
 *   (b) a HARD runtime re-check via [NetworkGate.isUploadAllowed] here, so the policy holds
 *       even if the constraint is loosened or the network flips mid-run.
 * The "Upload over cellular" setting widens both levels to any internet-validated network.
 *
 * After a batch returns HTTP 200: non-drone rows are DELETED; DRONE rows are flagged
 * synced = 1 and RETAINED on device forever (permanent local drone history, never re-uploaded).
 */
class UploadWorker(
    appContext: Context,
    params: WorkerParameters,
) : CoroutineWorker(appContext, params) {

    override suspend fun doWork(): Result {
        val config = SettingsStore(applicationContext).snapshot()

        // (b) The hard gate. Retry later rather than fail — the allowed network may return.
        if (!NetworkGate.isUploadAllowed(applicationContext, config.uploadOnCellular)) {
            Log.i(TAG, "No allowed network (cellular=${config.uploadOnCellular}) — holding uploads.")
            return Result.retry()
        }

        if (!config.hasCredentials) {
            Log.i(TAG, "No Jed account configured — sign in on the Settings screen.")
            report(false, "Sign in required (Settings)")
            return Result.retry()
        }

        val repo = SignalRepository.from(applicationContext)
        if (repo.countUnsynced() == 0) return Result.success()   // retained drone rows don't re-upload

        val api = ApiClientFactory.create(config.normalizedBaseUrl())
        val auth = config.basicAuthHeader()

        var uploaded = 0
        try {
            while (true) {
                // Re-assert the gate before every batch (network can drop mid-drain).
                if (!NetworkGate.isUploadAllowed(applicationContext, config.uploadOnCellular)) {
                    return Result.retry()
                }

                val rows = repo.getUnsynced(BATCH_SIZE)
                if (rows.isEmpty()) break

                val batch = IngestBatchDto(
                    sensor = SensorDto(
                        sensorId = config.sensorId,
                        deviceModel = config.deviceModel,
                        label = config.sensorLabel,
                    ),
                    signals = rows.map { it.toDto() },
                )

                val response = api.ingest(auth, batch)
                when {
                    response.code() == 200 -> {
                        // DRONE rows: retain forever (flag synced); everything else: delete.
                        val droneIds = rows.filter { it.signalType == "DRONE" }.map { it.id }
                        val otherIds = rows.filter { it.signalType != "DRONE" }.map { it.id }
                        if (droneIds.isNotEmpty()) repo.markSyncedByIds(droneIds)
                        if (otherIds.isNotEmpty()) repo.deleteByIds(otherIds)
                        uploaded += rows.size
                        if (rows.size < BATCH_SIZE) break      // drained
                    }
                    response.code() == 401 -> {
                        report(false, "Sign-in rejected — check username/password (401)")
                        return Result.failure()                // config problem; don't retry-loop
                    }
                    else -> {
                        report(false, "Server error HTTP ${response.code()}")
                        return Result.retry()
                    }
                }
            }
            report(true, "Uploaded $uploaded signal(s)")
            return Result.success()
        } catch (e: Exception) {
            Log.w(TAG, "Upload failed: ${e.message}")
            report(false, "Network error: ${e.message}")
            return Result.retry()
        }
    }

    private fun report(success: Boolean, message: String) {
        SensorState.lastUpload.value = UploadStatus(System.currentTimeMillis(), success, message)
    }

    private companion object {
        const val TAG = "UploadWorker"
        const val BATCH_SIZE = 200
    }
}

/** Map a buffered row to the ingest DTO, attaching drone telemetry only for DRONE rows. */
private fun SignalEntity.toDto(): SignalDto {
    val drone = if (signalType == "DRONE" && droneSerial != null && droneLat != null && droneLng != null) {
        DroneDto(
            droneSerial = droneSerial,
            droneLat = droneLat,
            droneLng = droneLng,
            altitudeM = altitudeM,
            heightM = heightM,
            heightAgl = heightAgl,
            pilotLat = pilotLat,
            pilotLng = pilotLng,
            speedMps = speedMps,
            headingDeg = headingDeg,
            uaType = uaType,
        )
    } else {
        null
    }
    return SignalDto(
        capturedAt = capturedAt,
        phoneLat = phoneLat,
        phoneLng = phoneLng,
        locationAccuracyM = locationAccuracyM,
        signalType = signalType,
        hardwareMac = hardwareMac,
        entityName = entityName,
        rssi = rssi,
        frequencyMhz = frequencyMhz,
        rawPayload = rawPayload,
        drone = drone,
    )
}
