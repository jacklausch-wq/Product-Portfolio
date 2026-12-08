package com.heimdall.sensor.camerasweep

import android.util.Log
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.net.DatagramPacket
import java.net.DatagramSocket
import java.net.InetAddress
import java.net.InetSocketAddress

/** One SSDP/UPnP responder: the IP it answered from and its advertised SERVER header. */
data class SsdpHit(val ip: String, val server: String?, val extra: String?)

/**
 * Sends ONE SSDP M-SEARCH multicast and collects unicast responses for a bounded window, capturing
 * each responder's SERVER header (and ST/USN for context). Read-only discovery — no follow-up
 * fetch of the LOCATION descriptor.
 */
object SsdpProbe {

    private const val TAG = "SsdpProbe"
    private const val SSDP_ADDR = "239.255.255.250"
    private const val SSDP_PORT = 1900
    private const val LISTEN_MS = 3_000
    private const val MAX_RESPONSES = 64

    suspend fun probe(): List<SsdpHit> = withContext(Dispatchers.IO) {
        val hits = mutableListOf<SsdpHit>()
        val request = (
            "M-SEARCH * HTTP/1.1\r\n" +
                "HOST: $SSDP_ADDR:$SSDP_PORT\r\n" +
                "MAN: \"ssdp:discover\"\r\n" +
                "MX: 2\r\n" +
                "ST: ssdp:all\r\n\r\n"
            ).toByteArray()

        var socket: DatagramSocket? = null
        try {
            socket = DatagramSocket().apply {
                reuseAddress = true
                soTimeout = 800
            }
            val group = InetAddress.getByName(SSDP_ADDR)
            socket.send(DatagramPacket(request, request.size, InetSocketAddress(group, SSDP_PORT)))

            val deadline = System.currentTimeMillis() + LISTEN_MS
            val seen = HashSet<String>()
            val buf = ByteArray(2048)
            while (System.currentTimeMillis() < deadline && seen.size < MAX_RESPONSES) {
                val packet = DatagramPacket(buf, buf.size)
                try {
                    socket.receive(packet)
                } catch (_: Exception) {
                    continue   // soTimeout tick — loop until the overall deadline
                }
                val ip = packet.address?.hostAddress ?: continue
                if (!seen.add(ip)) continue
                val text = String(packet.data, 0, packet.length, Charsets.ISO_8859_1)
                hits += SsdpHit(
                    ip = ip,
                    server = header(text, "server"),
                    extra = listOfNotNull(header(text, "st"), header(text, "usn"))
                        .joinToString("  ").ifBlank { null },
                )
            }
        } catch (e: Exception) {
            Log.v(TAG, "ssdp probe failed: ${e.message}")
        } finally {
            runCatching { socket?.close() }
        }
        hits
    }

    private fun header(raw: String, name: String): String? =
        raw.lineSequence()
            .firstOrNull { it.substringBefore(':').trim().equals(name, ignoreCase = true) }
            ?.substringAfter(':')?.trim()?.takeIf { it.isNotBlank() }
}
