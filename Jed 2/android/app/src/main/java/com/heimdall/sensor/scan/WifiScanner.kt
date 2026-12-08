package com.heimdall.sensor.scan

import android.annotation.SuppressLint
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.net.wifi.WifiManager
import android.os.Build
import android.util.Log
import androidx.core.content.ContextCompat
import com.heimdall.sensor.alert.ProximityAlertManager
import com.heimdall.sensor.data.SignalEntity
import com.heimdall.sensor.data.SignalRepository
import com.heimdall.sensor.location.LocationProvider
import com.heimdall.sensor.nowIso
import com.heimdall.sensor.opendroneid.DroneDetection
import com.heimdall.sensor.opendroneid.DroneTracker
import com.heimdall.sensor.opendroneid.OpenDroneIdParser
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.launch
import kotlin.math.abs

/**
 * Wi-Fi scanner. Kicks `WifiManager.startScan()` and listens for
 * SCAN_RESULTS_AVAILABLE_ACTION; each visible AP becomes a WIFI signal row stamped with
 * the current GPS fix.
 *
 * Note: `startScan()` is deprecated and OS-throttled (roughly 4 scans / 2 min in the
 * foreground). The service paces calls accordingly.
 */
class WifiScanner(
    private val context: Context,
    private val repo: SignalRepository,
    private val location: LocationProvider,
    private val scope: CoroutineScope,
    // P2: Wi-Fi Beacon Remote ID. Optional so the scanner still works without drone plumbing.
    private val droneTracker: DroneTracker? = null,
    private val alertManager: ProximityAlertManager? = null,
) {
    private val wifiManager =
        context.applicationContext.getSystemService(Context.WIFI_SERVICE) as WifiManager

    private var registered = false

    /**
     * Live insert gating (updated by the foreground service as toggles change).
     *  - [insertGenericRows] (scanWifi): insert ordinary AP rows. When false, the radio may still
     *    scan for drone Remote ID but no generic Wi-Fi rows are stored.
     *  - [routeDrone] (scanDrone): decode Wi-Fi-Beacon OpenDroneID and emit DRONE rows / alerts.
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
     * Per-BSSID dedup cache: BSSID -> (lastLoggedEpochMs, lastRssi). Mirrors [BleScanner]: an AP is
     * re-logged only once its dedup window elapses or its RSSI moves materially. Drone Wi-Fi-Beacon
     * frames bypass this entirely (handled in [maybeDecodeWifiRemoteId]).
     */
    private val lastLogged = java.util.concurrent.ConcurrentHashMap<String, Pair<Long, Int>>()

    @Volatile
    private var lastPruneMs = 0L

    private val receiver = object : BroadcastReceiver() {
        override fun onReceive(ctx: Context?, intent: Intent?) {
            handleResults()
        }
    }

    fun start() {
        if (!registered) {
            ContextCompat.registerReceiver(
                context,
                receiver,
                IntentFilter(WifiManager.SCAN_RESULTS_AVAILABLE_ACTION),
                ContextCompat.RECEIVER_NOT_EXPORTED,
            )
            registered = true
        }
        triggerScan()
    }

    /** Ask the OS for a fresh scan. Safe to call on a timer; returns false if throttled/denied. */
    @SuppressLint("MissingPermission")
    fun triggerScan(): Boolean =
        try {
            @Suppress("DEPRECATION")
            wifiManager.startScan()
        } catch (e: SecurityException) {
            Log.w(TAG, "Wi-Fi scan denied: ${e.message}")
            false
        }

    @SuppressLint("MissingPermission")
    private fun handleResults() {
        val fix = location.current() ?: return           // drop until we have a GPS fix
        val results = try {
            wifiManager.scanResults
        } catch (e: SecurityException) {
            Log.w(TAG, "scanResults denied: ${e.message}")
            return
        }
        if (results.isEmpty()) return

        val capturedAt = nowIso()
        val nowMs = System.currentTimeMillis()
        val accuracy = fix.accuracyM?.toDouble()
        val insertGeneric = insertGenericRows
        val routeDrone = this.routeDrone
        maybePrune(nowMs)
        scope.launch {
            for (r in results) {
                // Generic AP row: gated on scanWifi AND deduped per-BSSID (drones bypass this).
                if (insertGeneric && shouldLogWifi(r.BSSID, r.level, nowMs)) {
                    @Suppress("DEPRECATION")
                    val ssid = r.SSID?.takeIf { it.isNotBlank() }
                    repo.insert(
                        SignalEntity(
                            capturedAt = capturedAt,
                            phoneLat = fix.lat,
                            phoneLng = fix.lng,
                            locationAccuracyM = accuracy,
                            signalType = "WIFI",
                            hardwareMac = r.BSSID,
                            entityName = ssid,
                            rssi = r.level,
                            frequencyMhz = r.frequency,
                            rawPayload = mapOf(
                                "capabilities" to r.capabilities,
                                "channel_width" to r.channelWidth,
                                "is_80211mc_responder" to r.is80211mcResponder,
                            ),
                        ),
                    )
                }

                // P2 — OpenDroneID over Wi-Fi Beacon vendor IEs (API 30+). Every drone frame flows
                // through (never deduped) so a drone's full track is captured; gated on scanDrone.
                if (routeDrone) {
                    maybeDecodeWifiRemoteId(r, fix.lat, fix.lng, accuracy, capturedAt, nowMs)
                }
            }
        }
    }

    /**
     * Returns true (and refreshes the cache) when this BSSID should be logged: it is new, its dedup
     * window elapsed, or its RSSI changed by at least [RSSI_DELTA_DB]. A null BSSID always logs.
     */
    private fun shouldLogWifi(bssid: String?, rssi: Int, nowMs: Long): Boolean {
        if (bssid == null) return true
        val prev = lastLogged[bssid]
        if (prev == null ||
            nowMs - prev.first >= DEDUP_WINDOW_MS ||
            abs(rssi - prev.second) >= RSSI_DELTA_DB
        ) {
            lastLogged[bssid] = nowMs to rssi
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

    /**
     * Inspect a scan result's vendor-specific Information Elements for an OpenDroneID Wi-Fi
     * Beacon message pack and, if present, emit a DRONE signal + proximity alert (mirrors the
     * BLE path). Requires the drone plumbing to be wired; otherwise a no-op.
     */
    private suspend fun maybeDecodeWifiRemoteId(
        result: android.net.wifi.ScanResult,
        phoneLat: Double,
        phoneLng: Double,
        accuracy: Double?,
        capturedAt: String,
        nowMs: Long,
    ) {
        val tracker = droneTracker ?: return
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.R) return   // getInformationElements() is API 30+
        val ies = try {
            result.informationElements
        } catch (e: Exception) {
            return
        }
        val bssid = result.BSSID ?: return
        for (ie in ies) {
            if (ie.id != IE_VENDOR_SPECIFIC) continue
            val buf = ie.bytes ?: continue
            val dup = buf.duplicate()
            val bytes = ByteArray(dup.remaining())
            dup.get(bytes)
            val messages = OpenDroneIdParser.parseWifiVendorIe(bytes)
            if (messages.isEmpty()) continue
            val detection = tracker.onMessages(bssid, result.level, messages, nowMs) ?: continue
            repo.insert(droneEntity(detection, phoneLat, phoneLng, accuracy, capturedAt))
            alertManager?.raiseDroneAlert(detection)
            return   // one Remote ID pack per beacon is enough
        }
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
            "source" to "opendroneid_wifi_beacon",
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

    fun stop() {
        if (registered) {
            runCatching { context.unregisterReceiver(receiver) }
            registered = false
        }
    }

    private companion object {
        const val TAG = "WifiScanner"

        /** 802.11 Vendor-Specific Information Element id (221 / 0xDD). */
        const val IE_VENDOR_SPECIFIC = 221

        /** A given BSSID is logged at most once per this window unless its RSSI shifts. */
        const val DEDUP_WINDOW_MS = 60_000L

        /** Minimum RSSI change (dB) that forces a re-log inside the dedup window. */
        const val RSSI_DELTA_DB = 10
    }
}
