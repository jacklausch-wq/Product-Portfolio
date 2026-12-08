package com.heimdall.sensor.ui

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.heimdall.sensor.SensorState
import com.heimdall.sensor.config.SensorConfig
import com.heimdall.sensor.config.SettingsStore
import com.heimdall.sensor.data.CameraCandidateEntity
import com.heimdall.sensor.data.SignalRepository
import com.heimdall.sensor.intel.DeviceIntelTracker
import com.heimdall.sensor.intel.DeviceSummary
import com.heimdall.sensor.service.ScanForegroundService
import com.heimdall.sensor.sync.UploadScheduler
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.launch

/** Backing state + control surface for the whole UI. */
class AppViewModel(app: Application) : AndroidViewModel(app) {

    private val settingsStore = SettingsStore(app)
    private val repo = SignalRepository.from(app)

    val config: StateFlow<SensorConfig?> =
        settingsStore.config.stateIn(viewModelScope, SharingStarted.Eagerly, null)

    val running: StateFlow<Boolean> = SensorState.running
    val phoneFix = SensorState.phoneFix
    val detections = SensorState.detections
    val lastUpload = SensorState.lastUpload

    val totalBuffered: StateFlow<Int> =
        repo.observeCount().stateIn(viewModelScope, SharingStarted.Eagerly, 0)
    val wifiCount: StateFlow<Int> =
        repo.observeCountByType("WIFI").stateIn(viewModelScope, SharingStarted.Eagerly, 0)
    val bleCount: StateFlow<Int> =
        repo.observeCountByType("BLE").stateIn(viewModelScope, SharingStarted.Eagerly, 0)
    val cellCount: StateFlow<Int> =
        repo.observeCountByType("CELL").stateIn(viewModelScope, SharingStarted.Eagerly, 0)
    val droneCount: StateFlow<Int> =
        repo.observeCountByType("DRONE").stateIn(viewModelScope, SharingStarted.Eagerly, 0)

    /** Live device-intelligence summaries (plain names, follower stats, marks). */
    val deviceSummaries: StateFlow<List<DeviceSummary>> = DeviceIntelTracker.summaries

    /** Hidden-Camera Finder candidates (ON-DEVICE ONLY — never uploaded). */
    val cameraCandidates: StateFlow<List<CameraCandidateEntity>> =
        repo.observeCameraCandidates().stateIn(viewModelScope, SharingStarted.Eagerly, emptyList())

    init {
        // Keep the tracker's MINE/FLAGGED cache in sync with Room even if the service is stopped.
        viewModelScope.launch {
            repo.observeMarks().collect { rows ->
                DeviceIntelTracker.setMarks(
                    mineSet = rows.filter { it.mark == ScanForegroundService.MARK_MINE }.map { it.mac }.toSet(),
                    flaggedSet = rows.filter { it.mark == ScanForegroundService.MARK_FLAGGED }.map { it.mac }.toSet(),
                )
            }
        }
    }

    fun markMine(mac: String) = viewModelScope.launch { repo.setMark(mac, ScanForegroundService.MARK_MINE) }
    fun markFlagged(mac: String) = viewModelScope.launch { repo.setMark(mac, ScanForegroundService.MARK_FLAGGED) }
    fun clearMark(mac: String) = viewModelScope.launch { repo.clearMark(mac) }

    // ---- Camera candidate controls ----
    fun dismissCamera(id: String) = viewModelScope.launch { repo.dismissCamera(id, true) }
    fun restoreCamera(id: String) = viewModelScope.launch { repo.dismissCamera(id, false) }
    fun whitelistCamera(id: String) = viewModelScope.launch { repo.whitelistCamera(id, true) }
    fun unwhitelistCamera(id: String) = viewModelScope.launch { repo.whitelistCamera(id, false) }

    fun startScanning() = ScanForegroundService.start(getApplication())

    fun stopScanning() = ScanForegroundService.stop(getApplication())

    fun uploadNow() = UploadScheduler.uploadNow(getApplication())

    fun saveSettings(
        baseUrl: String,
        username: String,
        password: String,
        sensorId: String,
        sensorLabel: String,
    ) {
        viewModelScope.launch {
            settingsStore.update(baseUrl, username, password, sensorId, sensorLabel)
        }
    }

    // ---- Per-scanner enable toggles (persist immediately; the running service re-evaluates live) ----
    fun setScanWifi(enabled: Boolean) = viewModelScope.launch { settingsStore.setScanWifi(enabled) }
    fun setScanBle(enabled: Boolean) = viewModelScope.launch { settingsStore.setScanBle(enabled) }
    fun setScanCell(enabled: Boolean) = viewModelScope.launch { settingsStore.setScanCell(enabled) }
    fun setScanDrone(enabled: Boolean) = viewModelScope.launch { settingsStore.setScanDrone(enabled) }
    fun setUploadOnCellular(enabled: Boolean) =
        viewModelScope.launch { settingsStore.setUploadOnCellular(enabled) }

    fun clearBuffer() {
        viewModelScope.launch { repo.clear() }
    }

    fun clearDetections() = SensorState.clearDetections()
}
