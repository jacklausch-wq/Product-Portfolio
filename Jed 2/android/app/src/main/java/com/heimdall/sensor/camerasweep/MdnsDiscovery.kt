package com.heimdall.sensor.camerasweep

import android.annotation.SuppressLint
import android.net.nsd.NsdManager
import android.net.nsd.NsdServiceInfo
import android.util.Log
import kotlinx.coroutines.delay
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.withTimeoutOrNull
import java.util.Collections
import kotlin.coroutines.resume

/** A camera-typical mDNS service resolved to a host IP. */
data class MdnsHit(val ip: String, val label: String)

/**
 * Bounded mDNS/DNS-SD discovery via [NsdManager]. Browses `_rtsp/_http/_hap._tcp` for a short
 * window, then sequentially resolves a capped subset to attribute each camera-typical service to
 * a host IP. Read-only; no connections beyond what the OS resolver does.
 */
class MdnsDiscovery(private val nsd: NsdManager) {

    @SuppressLint("MissingPermission")
    suspend fun discover(): List<MdnsHit> {
        val found = Collections.synchronizedList(mutableListOf<NsdServiceInfo>())
        val listeners = mutableListOf<NsdManager.DiscoveryListener>()

        for (type in CameraSignatures.MDNS_SERVICE_TYPES) {
            val listener = object : NsdManager.DiscoveryListener {
                override fun onServiceFound(serviceInfo: NsdServiceInfo) { found.add(serviceInfo) }
                override fun onDiscoveryStarted(serviceType: String) {}
                override fun onDiscoveryStopped(serviceType: String) {}
                override fun onServiceLost(serviceInfo: NsdServiceInfo) {}
                override fun onStartDiscoveryFailed(serviceType: String, errorCode: Int) {}
                override fun onStopDiscoveryFailed(serviceType: String, errorCode: Int) {}
            }
            try {
                nsd.discoverServices(type, NsdManager.PROTOCOL_DNS_SD, listener)
                listeners += listener
            } catch (e: Exception) {
                Log.v(TAG, "discover $type failed: ${e.message}")
            }
        }

        delay(DISCOVER_WINDOW_MS)
        listeners.forEach { runCatching { nsd.stopServiceDiscovery(it) } }

        val snapshot = found.toList()
            .distinctBy { "${it.serviceType}/${it.serviceName}" }
            .take(MAX_RESOLVE)

        val hits = mutableListOf<MdnsHit>()
        for (info in snapshot) {
            val typeIsRtsp = info.serviceType?.contains("_rtsp", ignoreCase = true) == true
            val typeIsHap = info.serviceType?.contains("_hap", ignoreCase = true) == true
            val nameTypical = CameraSignatures.looksCameraTypical(info.serviceName)
            // Skip resolving _http services that don't even name-match — keeps it bounded.
            if (!typeIsRtsp && !typeIsHap && !nameTypical) continue

            val resolved = resolve(info) ?: continue
            @Suppress("DEPRECATION")
            val ip = resolved.host?.hostAddress ?: continue
            val cameraTypical = when {
                typeIsRtsp -> true
                typeIsHap -> hapIsCamera(resolved)
                else -> nameTypical || CameraSignatures.looksCameraTypical(resolved.host?.hostName)
            }
            if (cameraTypical) {
                hits += MdnsHit(ip, "${info.serviceName} (${info.serviceType})")
            }
        }
        return hits
    }

    /** HomeKit accessory category ("ci" TXT): 17 = IP Camera, 18 = Video Doorbell. */
    private fun hapIsCamera(info: NsdServiceInfo): Boolean {
        val ci = info.attributes?.get("ci")?.let { String(it) }?.trim()
        return ci == "17" || ci == "18"
    }

    private suspend fun resolve(info: NsdServiceInfo): NsdServiceInfo? =
        withTimeoutOrNull(RESOLVE_TIMEOUT_MS) {
            suspendCancellableCoroutine { cont ->
                val listener = object : NsdManager.ResolveListener {
                    override fun onResolveFailed(si: NsdServiceInfo, errorCode: Int) {
                        if (cont.isActive) cont.resume(null)
                    }
                    override fun onServiceResolved(si: NsdServiceInfo) {
                        if (cont.isActive) cont.resume(si)
                    }
                }
                try {
                    @Suppress("DEPRECATION")
                    nsd.resolveService(info, listener)
                } catch (e: Exception) {
                    if (cont.isActive) cont.resume(null)
                }
            }
        }

    private companion object {
        const val TAG = "MdnsDiscovery"
        const val DISCOVER_WINDOW_MS = 6_000L
        const val RESOLVE_TIMEOUT_MS = 1_500L
        const val MAX_RESOLVE = 24
    }
}
