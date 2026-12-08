package com.heimdall.sensor.scan

import android.annotation.SuppressLint
import android.bluetooth.BluetoothAdapter
import android.bluetooth.BluetoothManager
import android.bluetooth.le.BluetoothLeScanner
import android.bluetooth.le.ScanCallback
import android.bluetooth.le.ScanResult
import android.bluetooth.le.ScanSettings
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.util.Log
import androidx.core.content.ContextCompat
import com.heimdall.sensor.alert.ProximityAlertManager
import com.heimdall.sensor.camerasweep.CameraBleMatcher
import com.heimdall.sensor.camerasweep.NetworkSweepManager
import com.heimdall.sensor.data.SignalEntity
import com.heimdall.sensor.data.SignalRepository
import com.heimdall.sensor.epochMsToIso
import com.heimdall.sensor.intel.DeviceIntelTracker
import com.heimdall.sensor.intel.PlainName
import com.heimdall.sensor.location.LocationProvider
import com.heimdall.sensor.opendroneid.DroneDetection
import com.heimdall.sensor.opendroneid.OpenDroneIdParser
import com.heimdall.sensor.opendroneid.DroneTracker
import com.heimdall.sensor.toHex
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.launch
import kotlin.math.abs

/**
 * Continuous BLE scanner. Every advertisement is (a) logged as a BLE signal and
 * (b) routed through the OpenDroneID parser. A decoded Remote ID match becomes a DRONE
 * signal and fires the proximity alert.
 *
 * We scan with a null filter and LOW_LATENCY mode because ODID service data (UUID 0xFFFA)
 * must be seen on every frame — filtering by name/UUID would miss short legacy adverts.
 */
class BleScanner(
    private val context: Context,
    private val repo: SignalRepository,
    private val location: LocationProvider,
    private val tracker: DroneTracker,
    private val alertManager: ProximityAlertManager,
    private val scope: CoroutineScope,
    // Optional Hidden-Camera Finder hook: BLE camera-vendor adverts are routed here (§3).
    private val cameraManager: NetworkSweepManager? = null,
) {
    private val adapter: BluetoothAdapter? by lazy {
        (context.getSystemService(Context.BLUETOOTH_SERVICE) as? BluetoothManager)?.adapter
    }
    private val scanner: BluetoothLeScanner?
        get() = adapter?.bluetoothLeScanner

    private var scanning = false

    /**
     * Live insert gating (updated by the foreground service as toggles change).
     *  - [insertGenericRows] (scanBle): insert ordinary BLE device rows. When false, the radio may
     *    still scan for drone Remote ID but no generic BLE rows are stored.
     *  - [routeDrone] (scanDrone): decode OpenDroneID adverts and emit DRONE rows / alerts. When
     *    false, the ODID parse/insert/alert path is skipped entirely.
     */
    @Volatile
    var insertGenericRows: Boolean = true
    @Volatile
    var routeDrone: Boolean = true

    /** Update the live insert gates. Radio start/stop is driven separately by the service. */
    fun setGate(insertGeneric: Boolean, routeDrone: Boolean) {
        this.insertGenericRows = insertGeneric
        this.routeDrone = routeDrone
    }

    /**
     * Per-address dedup cache: MAC -> (lastLoggedEpochMs, lastRssi). A device is re-logged only
     * once its dedup window elapses or its RSSI moves materially (so we still track approach/retreat).
     * Drones are never routed through this cache.
     */
    private val lastLogged = java.util.concurrent.ConcurrentHashMap<String, Pair<Long, Int>>()

    @Volatile
    private var lastPruneMs = 0L

    private val callback = object : ScanCallback() {
        override fun onScanResult(callbackType: Int, result: ScanResult) = handle(result)

        override fun onBatchScanResults(results: MutableList<ScanResult>) {
            results.forEach { handle(it) }
        }

        override fun onScanFailed(errorCode: Int) {
            // ALREADY_STARTED means a scan is in fact live — keep our flag true so the watchdog
            // doesn't thrash. Any other failure clears the flag so [ensureScanning] restarts it.
            if (errorCode == ScanCallback.SCAN_FAILED_ALREADY_STARTED) {
                Log.i(TAG, "BLE scan already started")
                scanning = true
            } else {
                Log.w(TAG, "BLE scan failed: $errorCode — will retry")
                scanning = false
            }
        }
    }

    /** Restart the scan whenever the Bluetooth adapter is toggled back on. */
    private var adapterReceiver: BroadcastReceiver? = null

    @SuppressLint("MissingPermission")
    fun start(): Boolean {
        registerAdapterReceiver()
        val s = scanner ?: run { Log.w(TAG, "No BLE scanner (adapter off?)"); return false }
        if (adapter?.isEnabled != true) { Log.w(TAG, "Bluetooth disabled"); return false }
        if (scanning) return true

        val settings = ScanSettings.Builder()
            .setScanMode(ScanSettings.SCAN_MODE_LOW_LATENCY)
            .setCallbackType(ScanSettings.CALLBACK_TYPE_ALL_MATCHES)
            .setReportDelay(0)
            .build()
        return try {
            s.startScan(/* filters = */ null, settings, callback)
            scanning = true
            true
        } catch (e: SecurityException) {
            Log.w(TAG, "BLE scan denied: ${e.message}")
            false
        }
    }

    /**
     * Watchdog hook: the foreground service calls this on its scan tick so a scan that died
     * (onScanFailed, adapter bounce, transient stack error) is brought back up while the phone
     * is locked/asleep. No-op when a scan is already running or the adapter is off.
     */
    @SuppressLint("MissingPermission")
    fun ensureScanning() {
        if (scanning) return
        if (adapter?.isEnabled == true) {
            Log.i(TAG, "BLE scan not running — restarting")
            start()
        }
    }

    @SuppressLint("MissingPermission")
    fun stop() {
        unregisterAdapterReceiver()
        if (!scanning) return
        runCatching { scanner?.stopScan(callback) }
        scanning = false
    }

    private fun registerAdapterReceiver() {
        if (adapterReceiver != null) return
        val receiver = object : BroadcastReceiver() {
            override fun onReceive(ctx: Context?, intent: Intent?) {
                when (intent?.getIntExtra(BluetoothAdapter.EXTRA_STATE, BluetoothAdapter.ERROR)) {
                    BluetoothAdapter.STATE_ON -> { scanning = false; start() }
                    BluetoothAdapter.STATE_OFF -> scanning = false
                }
            }
        }
        adapterReceiver = receiver
        ContextCompat.registerReceiver(
            context,
            receiver,
            IntentFilter(BluetoothAdapter.ACTION_STATE_CHANGED),
            ContextCompat.RECEIVER_NOT_EXPORTED,
        )
    }

    private fun unregisterAdapterReceiver() {
        adapterReceiver?.let { runCatching { context.unregisterReceiver(it) } }
        adapterReceiver = null
    }

    @SuppressLint("MissingPermission")
    private fun handle(result: ScanResult) {
        val fix = location.current() ?: return
        val record = result.scanRecord
        val rawBytes = record?.bytes
        val mac = result.device?.address ?: return
        val rssi = result.rssi
        val name = record?.deviceName
        val nowMs = System.currentTimeMillis()
        val capturedAt = epochMsToIso(nowMs)
        val accuracy = fix.accuracyM?.toDouble()
        val insertGeneric = insertGenericRows
        val routeDrone = this.routeDrone

        // REAL OpenDroneID decode of the raw advertisement bytes — skipped entirely when scanDrone
        // is off, so drone adverts are then treated as ordinary BLE devices.
        val odidMessages = if (routeDrone) OpenDroneIdParser.parseAdvertisement(rawBytes) else emptyList()
        val isDrone = odidMessages.isNotEmpty()

        // Feed the on-device device-intelligence tracker (follower detection / plain names).
        // Drones are excluded — they broadcast their own position and are handled separately.
        if (!isDrone) {
            val plain = PlainName.fromAdvBytes(rawBytes, name)
            DeviceIntelTracker.onBleDetection(mac, plain, rssi, fix.lat, fix.lng, nowMs)
            maybeFlagCameraBle(result, mac, name, fix.lat, fix.lng, nowMs)
        }

        // Keep the dedup cache bounded; runs roughly once per window.
        maybePrune(nowMs)

        scope.launch {
            // 1) Record the raw BLE observation. Drones bypass dedup entirely; ordinary BLE
            //    adverts are logged at most once per window unless RSSI moved materially.
            val bleEntity = SignalEntity(
                capturedAt = capturedAt,
                phoneLat = fix.lat,
                phoneLng = fix.lng,
                locationAccuracyM = accuracy,
                signalType = "BLE",
                hardwareMac = mac,
                entityName = name,
                rssi = rssi,
                frequencyMhz = null,
                rawPayload = mapOf(
                    "adv_hex" to rawBytes?.toHex(),
                    "tx_power" to record?.txPowerLevel,
                    "is_remote_id" to isDrone,
                ),
            )
            // Generic BLE row gated on scanBle (in Drone-only mode we store ONLY the decoded,
            // RID-hashed DRONE rows, never generic BLE observations).
            // Remote ID adverts are NEVER stored as generic rows: adv_hex would carry the raw serial.
            if (insertGeneric && !isDrone && shouldLogBle(mac, rssi, nowMs)) {
                repo.insert(bleEntity)
            }

            // 2) If it's a Remote ID broadcast, merge across frames and maybe emit a DRONE.
            //    (isDrone can only be true when scanDrone/routeDrone is on.)
            if (isDrone) {
                val detection = tracker.onMessages(mac, rssi, odidMessages, nowMs)
                if (detection != null) {
                    repo.insert(droneEntity(detection, fix.lat, fix.lng, accuracy, capturedAt))
                    alertManager.raiseDroneAlert(detection)
                }
            }
        }
    }

    /**
     * §3 — inspect a (non-drone) advertisement's manufacturer IDs / service UUIDs / local name for
     * a known camera-vendor BLE signature and, if matched, hand it to the camera manager as a
     * low-weight corroborating sighting. No-op when the camera hook isn't wired.
     */
    private fun maybeFlagCameraBle(
        result: ScanResult,
        mac: String,
        name: String?,
        lat: Double,
        lng: Double,
        nowMs: Long,
    ) {
        val mgr = cameraManager ?: return
        val record = result.scanRecord ?: return

        val companyIds = HashSet<Int>()
        val mfg = record.manufacturerSpecificData
        if (mfg != null) {
            for (i in 0 until mfg.size()) companyIds.add(mfg.keyAt(i))
        }
        val uuids = record.serviceUuids?.map { it.uuid.toString() } ?: emptyList()

        val match = CameraBleMatcher.match(name, companyIds, uuids) ?: return
        mgr.onBleCameraSighting(mac, match, name, result.rssi, lat, lng, nowMs)
    }

    /**
     * Returns true (and refreshes the cache) when this address should be logged: it is new, its
     * dedup window has elapsed, or its RSSI changed by at least [RSSI_DELTA_DB]. Otherwise false.
     */
    private fun shouldLogBle(mac: String, rssi: Int, nowMs: Long): Boolean {
        val prev = lastLogged[mac]
        if (prev == null ||
            nowMs - prev.first >= DEDUP_WINDOW_MS ||
            abs(rssi - prev.second) >= RSSI_DELTA_DB
        ) {
            lastLogged[mac] = nowMs to rssi
            return true
        }
        return false
    }

    /** Drops stale cache entries at most once per window so the map can't grow unbounded. */
    private fun maybePrune(nowMs: Long) {
        if (nowMs - lastPruneMs < DEDUP_WINDOW_MS) return
        lastPruneMs = nowMs
        lastLogged.entries.removeIf { nowMs - it.value.first > DEDUP_WINDOW_MS }
    }

    private fun droneEntity(
        d: DroneDetection,
        phoneLat: Double,
        phoneLng: Double,
        accuracy: Double?,
        capturedAt: String,
    ): SignalEntity = SignalEntity(
        capturedAt = capturedAt,
        phoneLat = phoneLat,
        phoneLng = phoneLng,
        locationAccuracyM = accuracy,
        signalType = "DRONE",
        hardwareMac = d.macAddress,
        entityName = d.serial,
        rssi = d.rssi,
        frequencyMhz = null,
        rawPayload = mapOf(
            "id_type" to d.idType,
            "ua_type" to d.uaType,
            "source" to "opendroneid_bt4_legacy",
            "make" to d.make,
            "operator_id" to d.operatorId,
            "self_id" to d.selfIdDesc,
            "speed_vertical_mps" to d.speedVerticalMps,
        ),
        droneSerial = d.serial,
        droneLat = d.droneLat,
        droneLng = d.droneLng,
        altitudeM = d.altitudeM,
        heightM = d.heightM,
        heightAgl = d.heightAgl,
        pilotLat = d.pilotLat,
        pilotLng = d.pilotLng,
        speedMps = d.speedMps,
        headingDeg = d.headingDeg,
        uaType = d.uaType,
    )

    private companion object {
        const val TAG = "BleScanner"

        /** A given BLE address is logged at most once per this window unless its RSSI shifts. */
        const val DEDUP_WINDOW_MS = 60_000L

        /** Minimum RSSI change (dB) that forces a re-log inside the dedup window. */
        const val RSSI_DELTA_DB = 10
    }
}
