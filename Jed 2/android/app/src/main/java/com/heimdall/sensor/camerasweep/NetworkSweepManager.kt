package com.heimdall.sensor.camerasweep

import android.content.Context
import android.net.ConnectivityManager
import android.net.LinkProperties
import android.net.Network
import android.net.NetworkCapabilities
import android.net.NetworkRequest
import android.net.nsd.NsdManager
import android.net.wifi.WifiInfo
import android.util.Log
import com.heimdall.sensor.SensorState
import com.heimdall.sensor.alert.ProximityAlertManager
import com.heimdall.sensor.camerasweep.CameraSignatures as Sig
import com.heimdall.sensor.data.CameraCandidateEntity
import com.heimdall.sensor.data.SignalEntity
import com.heimdall.sensor.data.SignalRepository
import com.heimdall.sensor.nowIso
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.launch
import java.net.Inet4Address
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.atomic.AtomicBoolean

/**
 * Owns the Hidden-Camera Finder network path (§2) end to end:
 *  - registers a Wi-Fi [ConnectivityManager.NetworkCallback] and, on join, kicks a debounced
 *    one-shot subnet sweep (TCP connect + banner + mDNS + SSDP);
 *  - aggregates per-host signals, scores them ([CameraScorer]) and persists candidates;
 *  - applies dedup + the new-network/new-location re-alert rules (§4/§5).
 *
 * Candidates are always written to the on-device `camera_candidates` table (the permanent
 * phone-side record + Cameras UI, unchanged). ADDITIONALLY, whenever a candidate fires the camera
 * notification, it is mirrored into the uploadable `signals` table as a "CAMERA" row so confirmed
 * detections reach the user's own backend/desktop over the normal Wi-Fi sync. The mirror reuses the
 * exact same dedup/re-alert gating as [raiseAlert], so it emits once per candidate per network /
 * on a tier upgrade, not once per sweep.
 */
class NetworkSweepManager(
    private val context: Context,
    private val repo: SignalRepository,
    private val alertManager: ProximityAlertManager,
    private val scope: CoroutineScope,
) {
    private val cm = context.getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager
    private val nsd = context.getSystemService(Context.NSD_SERVICE) as? NsdManager

    private val wifiInfoByNetwork = ConcurrentHashMap<Network, WifiInfo>()
    /** networkTag -> last sweep epoch ms, for the 30 s per-SSID/BSSID debounce. */
    private val lastSweepByTag = ConcurrentHashMap<String, Long>()
    private val sweeping = AtomicBoolean(false)

    /** mac -> (lastProcessedMs, lastLocTag) so we don't hammer Room on every BLE advert. */
    private val bleDebounce = ConcurrentHashMap<String, Pair<Long, String>>()

    private var callback: ConnectivityManager.NetworkCallback? = null

    fun attach() {
        if (callback != null) return
        val request = NetworkRequest.Builder()
            .addTransportType(NetworkCapabilities.TRANSPORT_WIFI)
            .build()
        val cb = object : ConnectivityManager.NetworkCallback() {
            override fun onAvailable(network: Network) = onWifi(network)
            override fun onCapabilitiesChanged(network: Network, caps: NetworkCapabilities) {
                (caps.transportInfo as? WifiInfo)?.let { wifiInfoByNetwork[network] = it }
                onWifi(network)
            }
            override fun onLost(network: Network) { wifiInfoByNetwork.remove(network) }
        }
        try {
            cm.registerNetworkCallback(request, cb)
            callback = cb
            Log.i(TAG, "NetworkSweepManager attached")
        } catch (e: Exception) {
            Log.w(TAG, "registerNetworkCallback failed: ${e.message}")
        }
    }

    fun detach() {
        callback?.let { runCatching { cm.unregisterNetworkCallback(it) } }
        callback = null
        wifiInfoByNetwork.clear()
    }

    private fun onWifi(network: Network) {
        val lp = runCatching { cm.getLinkProperties(network) }.getOrNull() ?: return
        val tag = networkTag(network, lp)
        val now = System.currentTimeMillis()
        val last = lastSweepByTag[tag]
        if (last != null && now - last < DEBOUNCE_MS) return
        lastSweepByTag[tag] = now
        scope.launch { runCatching { runSweep(network, lp, tag) } }
    }

    // ── Subnet sweep (§2) ────────────────────────────────────────────────────────────────
    private suspend fun runSweep(network: Network, lp: LinkProperties, networkTag: String) {
        if (!sweeping.compareAndSet(false, true)) {
            Log.i(TAG, "sweep already running — skipping")
            return
        }
        try {
            val v4 = lp.linkAddresses.firstOrNull {
                it.address is Inet4Address && !it.address.isLoopbackAddress && !it.address.isLinkLocalAddress
            } ?: run { Log.i(TAG, "no usable IPv4 — skipping sweep"); return }

            val localIp = v4.address.hostAddress ?: return
            val hosts = SubnetSweeper.hostsToScan(localIp, v4.prefixLength)
            Log.i(TAG, "sweep '$networkTag' from $localIp/${v4.prefixLength}: ${hosts.size} hosts")
            if (hosts.isEmpty()) return

            val findings = HashMap<String, HostFindings>()
            fun findingFor(ip: String) = findings.getOrPut(ip) { HostFindings(ip) }

            // 1) TCP connect sweep.
            val openPorts = SubnetSweeper.tcpSweep(hosts)
            openPorts.forEach { (ip, ports) -> findingFor(ip).openPorts.addAll(ports) }

            // 2) mDNS / DNS-SD.
            nsd?.let { manager ->
                runCatching { MdnsDiscovery(manager).discover() }.getOrDefault(emptyList())
                    .forEach { hit -> findingFor(hit.ip).mdns = hit.label }
            }

            // 3) SSDP / UPnP.
            runCatching { SsdpProbe.probe() }.getOrDefault(emptyList()).forEach { hit ->
                findingFor(hit.ip).ssdpServer = hit.server ?: hit.extra
            }

            // 4) Banner grab — only on hosts that answered a camera-candidate port.
            for ((ip, ports) in openPorts) {
                val f = findingFor(ip)
                ports.firstOrNull { it in Sig.HTTP_BANNER_PORTS }?.let { port ->
                    f.httpBanner = SubnetSweeper.grabHttpBanner(ip, port)
                }
                ports.firstOrNull { it in Sig.RTSP_PORTS }?.let { port ->
                    f.rtspServer = SubnetSweeper.grabRtspServer(ip, port)
                }
            }

            // 5) Score + persist + alert.
            val now = System.currentTimeMillis()
            for ((ip, f) in findings) {
                val scored = CameraScorer.scoreHost(f)
                persistNetHost(ip, networkTag, scored, now)
            }
            Log.i(TAG, "sweep '$networkTag' done: ${findings.size} hosts with signals")
        } finally {
            sweeping.set(false)
        }
    }

    private suspend fun persistNetHost(ip: String, networkTag: String, scored: ScoredCandidate, now: Long) {
        if (scored.score < Sig.SCORE_LIKELY) return   // below "likely camera" — not catalogued
        val existing = repo.findCameraById(ip)
        val row = CameraCandidateEntity(
            id = ip,
            kind = "NET",
            score = scored.score,
            matchedSignals = scored.signals.joinToString("  |  "),
            firstSeen = existing?.firstSeen ?: now,
            lastSeen = now,
            networkTag = networkTag,
            label = scored.label ?: existing?.label,
            dismissed = existing?.dismissed ?: false,
            whitelisted = existing?.whitelisted ?: false,
        )
        repo.upsertCameraCandidate(row)

        if (row.whitelisted || row.dismissed) return
        val shouldAlert = when {
            existing == null -> true                                    // (a) new device on the known network
            existing.networkTag != networkTag -> true                   // (b) known device on a new network
            existing.score < Sig.SCORE_CONFIRMED && scored.score >= Sig.SCORE_CONFIRMED -> true  // upgraded
            else -> false                                               // dedup: same device, same network
        }
        if (shouldAlert) {
            raiseAlert(row)
            mirrorCameraToSignals(
                id = ip,
                kind = "NET",
                score = row.score,
                signals = scored.signals,
                networkTag = networkTag,
                ip = ip,
                label = row.label,
                rssi = null,                       // network hit — no radio RSSI
            )
        }
    }

    // ── BLE corroboration (§3) ─────────────────────────────────────────────────────────
    /** Called by [com.heimdall.sensor.scan.BleScanner] for each camera-vendor advertisement. */
    fun onBleCameraSighting(
        mac: String,
        match: BleCameraMatch,
        deviceName: String?,
        rssi: Int?,
        lat: Double,
        lng: Double,
        nowMs: Long,
    ) {
        val locTag = "loc:%.3f,%.3f".format(lat, lng)   // ~100 m coarse cell
        val prev = bleDebounce[mac]
        if (prev != null && nowMs - prev.first < BLE_DEBOUNCE_MS && prev.second == locTag) return
        bleDebounce[mac] = nowMs to locTag

        scope.launch {
            val scored = CameraScorer.scoreBle(match, deviceName)
            val existing = repo.findCameraById(mac)
            val row = CameraCandidateEntity(
                id = mac,
                kind = "BLE",
                score = maxOf(existing?.score ?: 0, scored.score),
                matchedSignals = scored.signals.joinToString("  |  "),
                firstSeen = existing?.firstSeen ?: nowMs,
                lastSeen = nowMs,
                networkTag = locTag,
                label = scored.label ?: existing?.label,
                dismissed = existing?.dismissed ?: false,
                whitelisted = existing?.whitelisted ?: false,
            )
            repo.upsertCameraCandidate(row)

            if (row.whitelisted || row.dismissed) return@launch
            // (b) known camera-signature device now at a NEW location it was never seen at.
            // Silent on first-ever sighting to avoid neighbours'-doorbell noise.
            if (existing?.networkTag != null && existing.networkTag != locTag) {
                raiseAlert(row)
                mirrorCameraToSignals(
                    id = mac,
                    kind = "BLE",
                    score = row.score,
                    signals = scored.signals,
                    networkTag = locTag,
                    ip = null,                     // BLE-signature hit — no IP
                    label = row.label,
                    rssi = rssi,
                )
            }
        }
    }

    private fun raiseAlert(row: CameraCandidateEntity) {
        alertManager.raiseCameraAlert(
            id = row.id,
            score = row.score,
            tier = CameraScorer.tier(row.score),
            label = row.label,
            matchedSignals = row.matchedSignals,
            networkTag = row.networkTag,
        )
    }

    /**
     * Parallel path (ADD-ONLY): mirror a camera candidate that just fired the notification into the
     * uploadable `signals` table as a "CAMERA" row, stamped with the current GPS fix, so it reaches
     * the user's own backend/desktop via the normal Wi-Fi sync. Non-drone, so the upload worker
     * deletes it locally after a 200 — the `camera_candidates` table remains the durable phone-side
     * record. Called only from the [raiseAlert]-gated points, so it inherits the same
     * once-per-candidate-per-network / tier-upgrade dedup and never spams a row per sweep.
     */
    private suspend fun mirrorCameraToSignals(
        id: String,
        kind: String,
        score: Int,
        signals: List<String>,
        networkTag: String,
        ip: String?,
        label: String?,
        rssi: Int?,
    ) {
        val fix = SensorState.phoneFix.value ?: return   // stamp with the current fix, like every scanner
        repo.insert(
            SignalEntity(
                capturedAt = nowIso(),
                phoneLat = fix.lat,
                phoneLng = fix.lng,
                locationAccuracyM = fix.accuracyM?.toDouble(),
                signalType = "CAMERA",
                hardwareMac = id,                 // IP for network hits, BLE MAC for BLE-signature hits
                entityName = cameraLabel(label, kind, score, signals),
                rssi = rssi,
                frequencyMhz = null,
                rawPayload = mapOf(
                    "score" to score,
                    "tier" to CameraScorer.tier(score),
                    "signals" to signals.joinToString(", "),
                    "network" to networkTag,
                    "ip" to ip,
                ),
            ),
        )
    }

    /** Short human label for the CAMERA signal row: vendor/model when known, else a generic. */
    private fun cameraLabel(label: String?, kind: String, score: Int, signals: List<String>): String = when {
        !label.isNullOrBlank() -> label
        kind == "NET" && signals.any { it.startsWith("RTSP port") } -> "IP camera (RTSP)"
        kind == "BLE" -> "Camera (BLE, score $score)"
        else -> "Camera (score $score)"
    }

    private fun networkTag(network: Network, lp: LinkProperties): String {
        val info = wifiInfoByNetwork[network]
        val ssid = info?.ssid?.trim('"')?.takeIf { it.isNotBlank() && it != "<unknown ssid>" }
        val bssid = info?.bssid?.takeIf { it.isNotBlank() && it != "02:00:00:00:00:00" }
        return when {
            ssid != null && bssid != null -> "$ssid|$bssid"
            ssid != null -> ssid
            bssid != null -> bssid
            else -> "wifi:${lp.interfaceName ?: "unknown"}"
        }
    }

    private companion object {
        const val TAG = "NetworkSweepManager"
        const val DEBOUNCE_MS = 30_000L
        const val BLE_DEBOUNCE_MS = 5 * 60_000L
    }
}
