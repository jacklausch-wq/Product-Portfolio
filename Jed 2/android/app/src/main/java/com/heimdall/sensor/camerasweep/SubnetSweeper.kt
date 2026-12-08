package com.heimdall.sensor.camerasweep

import android.util.Log
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Semaphore
import kotlinx.coroutines.sync.withPermit
import kotlinx.coroutines.withContext
import java.io.InputStream
import java.net.InetAddress
import java.net.InetSocketAddress
import java.net.Socket
import java.util.concurrent.ConcurrentHashMap

/**
 * The active LAN layer: enumerates the host range, runs a bounded TCP connect sweep and performs
 * read-only banner grabs. NEVER authenticates, brute-forces or pulls a stream (§non-goals).
 */
object SubnetSweeper {

    private const val TAG = "SubnetSweeper"
    private const val CONNECT_TIMEOUT_MS = 250
    private const val BANNER_READ_TIMEOUT_MS = 900
    private const val MAX_CONCURRENT = 32
    private const val MAX_BANNER_BYTES = 4096

    /**
     * Host list to sweep. Capped at a /24 (254 hosts): if the phone's prefix is wider than /24 we
     * only sweep the /24 around the phone to bound work; a narrower prefix is honored as-is.
     */
    fun hostsToScan(localIpv4: String, prefixLength: Int): List<String> {
        val ipInt = ipToInt(localIpv4) ?: return emptyList()
        val effectivePrefix = prefixLength.coerceIn(24, 32)   // cap width at /24, honor narrower
        if (effectivePrefix >= 31) return emptyList()          // /31,/32 have no usable host sweep
        val mask = (0xFFFFFFFFL shl (32 - effectivePrefix)) and 0xFFFFFFFFL
        val network = ipInt and mask
        val broadcast = network or (mask.inv() and 0xFFFFFFFFL)
        val out = ArrayList<String>()
        var host = network + 1
        while (host < broadcast) {
            if (host != ipInt) out += intToIp(host)
            host++
        }
        return out
    }

    /** Bounded TCP connect sweep. Returns ip -> set of open candidate ports. */
    suspend fun tcpSweep(hosts: List<String>): Map<String, MutableSet<Int>> = coroutineScope {
        val open = ConcurrentHashMap<String, MutableSet<Int>>()
        val gate = Semaphore(MAX_CONCURRENT)
        for (ip in hosts) {
            launch(Dispatchers.IO) {
                gate.withPermit {
                    for (port in CameraSignatures.PORTS) {
                        if (tcpConnect(ip, port)) {
                            open.getOrPut(ip) { sortedSetOf() }.add(port)
                        }
                    }
                }
            }
        }
        // structured concurrency: coroutineScope awaits all launched children
        open
    }

    private fun tcpConnect(ip: String, port: Int): Boolean =
        try {
            Socket().use { s ->
                s.connect(InetSocketAddress(ip, port), CONNECT_TIMEOUT_MS)
                true
            }
        } catch (_: Exception) {
            false
        }

    /**
     * Read-only HTTP banner grab: a single unauthenticated `GET /`. Captures the Server header and
     * the first ~4 KB (to find a model in a <title> or login banner). Never sends credentials.
     */
    suspend fun grabHttpBanner(ip: String, port: Int): String? = withContext(Dispatchers.IO) {
        try {
            Socket().use { s ->
                s.connect(InetSocketAddress(ip, port), CONNECT_TIMEOUT_MS)
                s.soTimeout = BANNER_READ_TIMEOUT_MS
                val req = "GET / HTTP/1.0\r\nHost: $ip\r\nUser-Agent: Jed\r\nConnection: close\r\n\r\n"
                s.getOutputStream().apply { write(req.toByteArray()); flush() }
                val raw = readUpTo(s.getInputStream(), MAX_BANNER_BYTES)
                extractHttpMarkers(raw)
            }
        } catch (e: Exception) {
            Log.v(TAG, "http banner $ip:$port failed: ${e.message}")
            null
        }
    }

    /** Read-only RTSP `OPTIONS` — captures the Server: header only. No stream, no auth. */
    suspend fun grabRtspServer(ip: String, port: Int): String? = withContext(Dispatchers.IO) {
        try {
            Socket().use { s ->
                s.connect(InetSocketAddress(ip, port), CONNECT_TIMEOUT_MS)
                s.soTimeout = BANNER_READ_TIMEOUT_MS
                val req = "OPTIONS rtsp://$ip:$port RTSP/1.0\r\nCSeq: 1\r\n\r\n"
                s.getOutputStream().apply { write(req.toByteArray()); flush() }
                val raw = readUpTo(s.getInputStream(), 1024)
                headerValue(raw, "server") ?: raw.lineSequence().firstOrNull()?.takeIf {
                    it.contains("RTSP", ignoreCase = true)
                }
            }
        } catch (e: Exception) {
            Log.v(TAG, "rtsp options $ip:$port failed: ${e.message}")
            null
        }
    }

    private fun readUpTo(input: InputStream, max: Int): String {
        val buf = ByteArray(max)
        var total = 0
        try {
            while (total < max) {
                val n = input.read(buf, total, max - total)
                if (n < 0) break
                total += n
            }
        } catch (_: Exception) {
            // soTimeout / reset — return whatever we captured
        }
        return String(buf, 0, total, Charsets.ISO_8859_1)
    }

    /** Pull the Server header + <title> out of an HTTP response into one compact banner string. */
    private fun extractHttpMarkers(raw: String): String? {
        if (raw.isBlank()) return null
        val server = headerValue(raw, "server")
        val realm = headerValue(raw, "www-authenticate")
        val title = Regex("<title>(.*?)</title>", RegexOption.IGNORE_CASE)
            .find(raw)?.groupValues?.getOrNull(1)?.trim()
        val parts = buildList {
            server?.let { add("Server: $it") }
            realm?.let { add("Auth: $it") }
            title?.takeIf { it.isNotBlank() }?.let { add("Title: $it") }
        }
        return parts.joinToString("  •  ").ifBlank { null }
    }

    private fun headerValue(raw: String, name: String): String? =
        raw.lineSequence()
            .firstOrNull { it.substringBefore(':').trim().equals(name, ignoreCase = true) }
            ?.substringAfter(':')?.trim()

    // ── IPv4 helpers ────────────────────────────────────────────────────────────────────
    private fun ipToInt(ip: String): Long? = try {
        val octets = InetAddress.getByName(ip).address
        if (octets.size != 4) null
        else ((octets[0].toLong() and 0xFF) shl 24) or
            ((octets[1].toLong() and 0xFF) shl 16) or
            ((octets[2].toLong() and 0xFF) shl 8) or
            (octets[3].toLong() and 0xFF)
    } catch (_: Exception) {
        null
    }

    private fun intToIp(v: Long): String =
        "${(v shr 24) and 0xFF}.${(v shr 16) and 0xFF}.${(v shr 8) and 0xFF}.${v and 0xFF}"
}
