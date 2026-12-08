package com.heimdall.sensor.service

import android.annotation.SuppressLint
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.PowerManager
import android.util.Log
import androidx.core.app.NotificationManagerCompat
import androidx.core.app.ServiceCompat
import androidx.lifecycle.LifecycleService
import androidx.lifecycle.lifecycleScope
import com.heimdall.sensor.SensorState
import com.heimdall.sensor.alert.ProximityAlertManager
import com.heimdall.sensor.camerasweep.NetworkSweepManager
import com.heimdall.sensor.config.SettingsStore
import com.heimdall.sensor.data.SignalRepository
import com.heimdall.sensor.intel.DeviceIntelTracker
import com.heimdall.sensor.location.LocationProvider
import com.heimdall.sensor.opendroneid.DroneTracker
import com.heimdall.sensor.scan.BleScanner
import com.heimdall.sensor.scan.CellScanner
import com.heimdall.sensor.scan.WifiScanner
import com.heimdall.sensor.sync.UploadScheduler
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch

/**
 * Persistent foreground service that hosts every scan loop so the OS won't kill collection
 * on screen-lock. Declared with foregroundServiceType="location" (manifest) and started with
 * FOREGROUND_SERVICE_TYPE_LOCATION so GPS keeps flowing in the background.
 */
class ScanForegroundService : LifecycleService() {

    // Dedicated IO scope for scanners + the scan tick; cancelled on destroy.
    private val ioScope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private var tickJob: Job? = null

    private lateinit var alertManager: ProximityAlertManager
    private lateinit var location: LocationProvider
    private lateinit var wifiScanner: WifiScanner
    private lateinit var bleScanner: BleScanner
    private lateinit var cellScanner: CellScanner
    private lateinit var repo: SignalRepository
    private lateinit var cameraSweep: NetworkSweepManager
    private lateinit var settings: SettingsStore

    /** Held while sensing so the CPU keeps servicing scans through Doze / screen-off. */
    private var wakeLock: PowerManager.WakeLock? = null

    private var started = false

    // Live per-scanner enable flags, kept in sync with DataStore. Default all-on so we behave
    // exactly as before if the config hasn't loaded yet. Note DRONE Remote ID rides the BLE + Wi-Fi
    // radios, so those radios run whenever scanDrone is on even if scanBle / scanWifi are off.
    @Volatile private var scanWifi = true
    @Volatile private var scanBle = true
    @Volatile private var scanCell = true
    @Volatile private var scanDrone = true
    @Volatile private var uploadOnCellular = false

    private fun wantWifiRadio() = scanWifi || scanDrone
    private fun wantBleRadio() = scanBle || scanDrone

    override fun onCreate() {
        super.onCreate()
        repo = SignalRepository.from(applicationContext)
        settings = SettingsStore(applicationContext)
        val tracker = DroneTracker()
        alertManager = ProximityAlertManager(applicationContext).also { it.ensureChannels() }
        location = LocationProvider(applicationContext)
        // Hidden-Camera Finder: Wi-Fi-join-triggered subnet sweep + BLE camera-vendor corroboration.
        cameraSweep = NetworkSweepManager(applicationContext, repo, alertManager, ioScope)
        // Wi-Fi scanner also gets the drone plumbing so Wi-Fi Beacon Remote ID emits alerts too.
        wifiScanner = WifiScanner(applicationContext, repo, location, ioScope, tracker, alertManager)
        bleScanner = BleScanner(applicationContext, repo, location, tracker, alertManager, ioScope, cameraSweep)
        cellScanner = CellScanner(applicationContext, repo, location, ioScope)

        // Route follower detections from the device-intel tracker to a high-priority alert.
        DeviceIntelTracker.followerAlert = { alertManager.raiseFollowerAlert(it) }

        // Seed MINE / FLAGGED classification so follower detection respects them headlessly,
        // then keep the in-memory cache in sync with Room.
        lifecycleScope.launch {
            repo.observeMarks().collect { rows ->
                DeviceIntelTracker.setMarks(
                    mineSet = rows.filter { it.mark == MARK_MINE }.map { it.mac }.toSet(),
                    flaggedSet = rows.filter { it.mark == MARK_FLAGGED }.map { it.mac }.toSet(),
                )
            }
        }

        // Mirror the live GPS fix into app-wide state for the map / UI.
        lifecycleScope.launch {
            location.fix.collect { SensorState.phoneFix.value = it }
        }

        // Observe the per-scanner toggles and apply them live: update each scanner's insert gates,
        // start/stop the Wi-Fi & BLE radios as the effective set changes, and refresh the notification.
        lifecycleScope.launch {
            settings.config.collect { cfg ->
                // DRONE-ONLY POLICY: Jed stores and uploads drone Remote ID exclusively. The
                // Wi-Fi/BLE radios keep scanning purely as RID carriers; generic Wi-Fi, BLE and
                // cellular rows are never inserted, regardless of any legacy saved toggles.
                scanWifi = false
                scanBle = false
                scanCell = false
                scanDrone = cfg.scanDrone
                wifiScanner.setGate(insertGeneric = false, routeDrone = cfg.scanDrone)
                bleScanner.setGate(insertGeneric = false, routeDrone = cfg.scanDrone)
                // Re-issue the periodic upload whenever the cellular policy flips, so the
                // WorkManager constraint tracks the setting live.
                if (started && cfg.uploadOnCellular != uploadOnCellular) {
                    uploadOnCellular = cfg.uploadOnCellular
                    UploadScheduler.schedulePeriodic(applicationContext, cfg.uploadOnCellular)
                } else {
                    uploadOnCellular = cfg.uploadOnCellular
                }
                applyRadioState()
            }
        }
    }

    /** Start/stop the Wi-Fi & BLE radios to match the effective toggle set, then refresh the note. */
    private fun applyRadioState() {
        if (!started) return
        if (wantWifiRadio()) runCatching { wifiScanner.start() } else runCatching { wifiScanner.stop() }
        if (wantBleRadio()) runCatching { bleScanner.start() } else runCatching { bleScanner.stop() }
        lifecycleScope.launch { updateNotificationCount() }
    }

    /** Human-readable list of the currently-enabled scanners for the foreground notification. */
    private fun activeScannersLabel(): String {
        val parts = buildList {
            if (scanWifi) add("Wi-Fi")
            if (scanBle) add("BLE")
            if (scanCell) add("Cell")
            if (scanDrone) add("Drone")
        }
        return if (parts.isEmpty()) "no scanners" else parts.joinToString(", ")
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        super.onStartCommand(intent, flags, startId)
        when (intent?.action) {
            ACTION_STOP -> { stopEverything(); return START_NOT_STICKY }
            else -> startEverything()
        }
        return START_STICKY
    }

    @SuppressLint("WakelockTimeout")
    private fun startEverything() {
        if (started) return
        started = true

        // PARTIAL_WAKE_LOCK: CPU stays on (screen/keyboard may be off) so scan callbacks keep
        // firing under Doze. Held for the whole sensing session; released in stop/onDestroy.
        if (wakeLock == null) {
            val pm = getSystemService(Context.POWER_SERVICE) as PowerManager
            wakeLock = pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, WAKE_LOCK_TAG).apply {
                setReferenceCounted(false)
            }
        }
        runCatching { wakeLock?.takeUnless { it.isHeld }?.acquire() }

        val notification = alertManager.buildForegroundNotification("Jed 2 is sensing — starting…")
        val type = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            ServiceInfo.FOREGROUND_SERVICE_TYPE_LOCATION
        } else {
            0
        }
        ServiceCompat.startForeground(this, ProximityAlertManager.FOREGROUND_NOTIFICATION_ID, notification, type)

        location.start()
        // Only bring up a radio if its scanner (or drone RID, which rides these radios) is enabled.
        val wifiOk = if (wantWifiRadio()) runCatching { wifiScanner.start() }.isSuccess else false
        val bleOk = if (wantBleRadio()) runCatching { bleScanner.start() }.getOrDefault(false) else false
        runCatching { cameraSweep.attach() }
        Log.i(TAG, "Scanners started (wifi=$wifiOk, ble=$bleOk, active=${activeScannersLabel()})")

        // Periodic upload (network-gated per the cellular setting) + an immediate attempt.
        UploadScheduler.schedulePeriodic(applicationContext, uploadOnCellular)
        UploadScheduler.uploadNow(applicationContext, uploadOnCellular)

        startScanTick()
        SensorState.running.value = true
    }

    /**
     * Drives Wi-Fi re-scan and cellular snapshots on a cadence (BLE scans continuously) and acts
     * as the BLE watchdog: [BleScanner.ensureScanning] restarts a scan that died while locked.
     */
    private fun startScanTick() {
        tickJob?.cancel()
        tickJob = ioScope.launch {
            var lastRoutineMs = 0L
            var lastWifiScanMs = 0L
            var lastBurstUploadMs = 0L
            while (isActive) {
                val nowMs = System.currentTimeMillis()
                // Burst mode: while a drone is actively being sensed (rolling window off the last
                // detection), re-scan Wi-Fi as fast as the OS allows so a Wi-Fi-Beacon Remote ID
                // track gets dense samples instead of one point per 30 s. Requires "Wi-Fi scan
                // throttling" OFF in Developer Options to take effect — with throttling on, the
                // extra startScan() calls fail silently and cost nothing.
                val burst = scanDrone && nowMs - SensorState.lastDroneSeenMs < DRONE_BURST_WINDOW_MS
                val wifiInterval = if (burst) DRONE_BURST_INTERVAL_MS else SCAN_INTERVAL_MS
                if (wantWifiRadio() && nowMs - lastWifiScanMs >= wifiInterval) {
                    lastWifiScanMs = nowMs
                    runCatching { wifiScanner.triggerScan() }
                }
                if (wantBleRadio()) runCatching { bleScanner.ensureScanning() }
                // Cell snapshots + notification refresh stay on the routine cadence during a burst.
                if (nowMs - lastRoutineMs >= SCAN_INTERVAL_MS) {
                    lastRoutineMs = nowMs
                    if (scanCell) runCatching { cellScanner.scanOnce() }
                    updateNotificationCount()
                }
                // While tracking a drone, drain the buffer every minute so its track reaches the
                // backend (and the desktop map) near-live instead of on the 15-min cycle.
                if (burst && nowMs - lastBurstUploadMs >= BURST_UPLOAD_INTERVAL_MS) {
                    lastBurstUploadMs = nowMs
                    runCatching { UploadScheduler.uploadNow(applicationContext, uploadOnCellular) }
                }
                // Short tick so a drone appearing mid-sleep enters burst cadence within ~5 s,
                // not up to 30 s later.
                delay(TICK_MS)
            }
        }
    }

    private suspend fun updateNotificationCount() {
        val buffered = runCatching { repo.count() }.getOrDefault(0)
        val nearby = runCatching { DeviceIntelTracker.nearbyCount() }.getOrDefault(0)
        val notification = alertManager.buildForegroundNotification(
            "Jed 2: ${activeScannersLabel()} • $nearby nearby • $buffered buffered",
        )
        runCatching {
            NotificationManagerCompat.from(this)
                .notify(ProximityAlertManager.FOREGROUND_NOTIFICATION_ID, notification)
        }
    }

    private fun stopEverything() {
        if (!started) { stopSelf(); return }
        started = false
        tickJob?.cancel()
        runCatching { wifiScanner.stop() }
        runCatching { bleScanner.stop() }
        runCatching { cameraSweep.detach() }
        runCatching { location.stop() }
        releaseWakeLock()
        UploadScheduler.cancelAll(applicationContext)
        SensorState.running.value = false
        ServiceCompat.stopForeground(this, ServiceCompat.STOP_FOREGROUND_REMOVE)
        stopSelf()
    }

    override fun onDestroy() {
        tickJob?.cancel()
        runCatching { wifiScanner.stop() }
        runCatching { bleScanner.stop() }
        runCatching { cameraSweep.detach() }
        runCatching { location.stop() }
        releaseWakeLock()
        ioScope.coroutineContext[Job]?.cancel()
        SensorState.running.value = false
        super.onDestroy()
    }

    private fun releaseWakeLock() {
        runCatching { wakeLock?.takeIf { it.isHeld }?.release() }
    }

    companion object {
        private const val TAG = "ScanForegroundService"
        private const val SCAN_INTERVAL_MS = 30_000L   // Wi-Fi startScan is OS-throttled (~4/2min)

        /** Loop granularity; burst entry latency is bounded by this. */
        private const val TICK_MS = 5_000L

        /** Wi-Fi re-scan cadence while a drone is actively being tracked (throttling must be off). */
        private const val DRONE_BURST_INTERVAL_MS = 5_000L

        /** How long after the last drone detection the burst cadence is kept up. */
        private const val DRONE_BURST_WINDOW_MS = 3 * 60_000L

        /** Upload cadence while a drone is being tracked, so tracks land near-live. */
        private const val BURST_UPLOAD_INTERVAL_MS = 60_000L
        private const val WAKE_LOCK_TAG = "jed:scan"

        const val MARK_MINE = "MINE"
        const val MARK_FLAGGED = "FLAGGED"

        const val ACTION_START = "com.heimdall.sensor.action.START"
        const val ACTION_STOP = "com.heimdall.sensor.action.STOP"

        fun start(context: Context) {
            val intent = Intent(context, ScanForegroundService::class.java).apply { action = ACTION_START }
            context.startForegroundService(intent)
        }

        fun stop(context: Context) {
            val intent = Intent(context, ScanForegroundService::class.java).apply { action = ACTION_STOP }
            context.startService(intent)
        }
    }
}
