package com.heimdall.sensor.intel

import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import java.util.ArrayDeque
import java.util.concurrent.ConcurrentHashMap
import kotlin.math.cos
import kotlin.math.max
import kotlin.math.roundToInt

/** How the user has classified a device. */
enum class DeviceMark { NONE, MINE, FLAGGED }

/** A snapshot of one tracked device, surfaced to the UI. */
data class DeviceSummary(
    val mac: String,
    val plainName: String,
    val firstSeenMs: Long,
    val lastSeenMs: Long,
    val timesSeen: Int,
    val lastRssi: Int?,
    val distinctLocations: Int,
    val distinctTimeBuckets: Int,
    val mark: DeviceMark,
    val lastPhoneLat: Double,
    val lastPhoneLng: Double,
)

/** Payload handed to the alert layer when a follower is detected. */
data class FollowerAlert(
    val mac: String,
    val plainName: String,
    val timesSeen: Int,
    val minutes: Long,
    val flagged: Boolean,
)

/**
 * On-device "device intelligence": as BLE detections stream in, it keeps per-MAC rolling stats
 * (first/last seen, distinct rounded-GPS cells, distinct ~5-min time buckets, last RSSI, plain
 * name) plus a short history of the phone's own GPS so it can tell whether *we* are moving.
 *
 * Follower rule: when the phone has MOVED (own GPS spread over the last ~10 min exceeds ~75 m)
 * AND a non-MINE device has been seen in >=3 distinct time buckets across >=3 distinct locations
 * spanning >=50 m, a high-priority follower alert is raised (debounced ~15 min/device). FLAGGED
 * devices use relaxed thresholds and a shorter debounce.
 *
 * Process-scoped singleton — the foreground service feeds it and wires [followerAlert]; the UI
 * observes [summaries] and pushes mark changes via [setMarks].
 */
object DeviceIntelTracker {

    // ── Tunables ────────────────────────────────────────────────────────────────
    private const val BUCKET_MS = 5 * 60_000L            // 5-minute time buckets
    private const val PHONE_WINDOW_MS = 10 * 60_000L     // movement look-back window
    private const val PHONE_MOVE_M = 75.0                // phone must have moved this far
    private const val REC_TTL_MS = 30 * 60_000L          // forget a device after 30 min silence
    private const val MIN_COUNT_INTERVAL_MS = 2_000L     // rate-limit per-device counting
    private const val RECOMPUTE_THROTTLE_MS = 1_000L
    private const val MAX_CELLS = 64

    // Follower thresholds (normal / flagged).
    private const val MIN_BUCKETS = 3
    private const val MIN_BUCKETS_FLAGGED = 2
    private const val MIN_CELLS = 3
    private const val MIN_CELLS_FLAGGED = 2
    private const val MIN_SPAN_M = 50.0
    private const val MIN_SPAN_M_FLAGGED = 30.0
    private const val DEBOUNCE_MS = 15 * 60_000L
    private const val DEBOUNCE_MS_FLAGGED = 5 * 60_000L

    private class GeoCell(val latE4: Int, val lngE4: Int) {
        override fun equals(other: Any?) = other is GeoCell && latE4 == other.latE4 && lngE4 == other.lngE4
        override fun hashCode() = 31 * latE4 + lngE4
    }

    private class Rec(var firstSeenMs: Long, var plainName: String) {
        var lastSeenMs: Long = firstSeenMs
        var lastRssi: Int? = null
        var count: Int = 0
        val buckets = HashSet<Long>()
        val cells = LinkedHashSet<GeoCell>()
        var lastPhoneLat = 0.0
        var lastPhoneLng = 0.0
    }

    private val recs = ConcurrentHashMap<String, Rec>()
    private val phonePos = ArrayDeque<DoubleArray>()     // [lat, lng, timeMs]
    private val lastAlertMs = ConcurrentHashMap<String, Long>()

    @Volatile private var mine: Set<String> = emptySet()
    @Volatile private var flagged: Set<String> = emptySet()
    @Volatile private var lastRecomputeMs = 0L

    /** Set by the foreground service; invoked when a follower is confirmed. */
    @Volatile var followerAlert: ((FollowerAlert) -> Unit)? = null

    private val _summaries = MutableStateFlow<List<DeviceSummary>>(emptyList())
    val summaries: StateFlow<List<DeviceSummary>> = _summaries.asStateFlow()

    /** Replace the MINE / FLAGGED classification sets (from Room). */
    fun setMarks(mineSet: Set<String>, flaggedSet: Set<String>) {
        mine = mineSet
        flagged = flaggedSet
        recompute()
    }

    /** Number of distinct devices seen within [windowMs] of [nowMs] — used for the notification. */
    fun nearbyCount(nowMs: Long = System.currentTimeMillis(), windowMs: Long = BUCKET_MS): Int =
        recs.count { nowMs - it.value.lastSeenMs <= windowMs }

    /**
     * Feed one non-drone BLE detection. Cheap and thread-safe; heavy work is throttled.
     */
    @Synchronized
    fun onBleDetection(
        mac: String,
        plainName: String,
        rssi: Int?,
        phoneLat: Double,
        phoneLng: Double,
        nowMs: Long = System.currentTimeMillis(),
    ) {
        // Track our own movement.
        phonePos.addLast(doubleArrayOf(phoneLat, phoneLng, nowMs.toDouble()))
        while (phonePos.isNotEmpty() && nowMs - phonePos.peekFirst()[2].toLong() > PHONE_WINDOW_MS) {
            phonePos.pollFirst()
        }

        val rec = recs.getOrPut(mac) { Rec(nowMs, plainName) }
        val prevSeen = rec.lastSeenMs
        val throttled = rec.count > 0 && nowMs - prevSeen < MIN_COUNT_INTERVAL_MS

        rec.lastSeenMs = nowMs
        rec.lastRssi = rssi
        if (plainName != PlainName.UNKNOWN) rec.plainName = plainName
        rec.lastPhoneLat = phoneLat
        rec.lastPhoneLng = phoneLng

        if (!throttled) {
            rec.count++
            rec.buckets.add(nowMs / BUCKET_MS)
            addCell(rec, phoneLat, phoneLng)
        }

        pruneRecs(nowMs)
        if (mac !in mine) maybeFollower(mac, rec, nowMs)
        maybeRecompute(nowMs)
    }

    private fun addCell(rec: Rec, lat: Double, lng: Double) {
        val cell = GeoCell((lat * 1e4).roundToInt(), (lng * 1e4).roundToInt())
        if (rec.cells.contains(cell)) return
        if (rec.cells.size >= MAX_CELLS) {
            val it = rec.cells.iterator(); it.next(); it.remove()
        }
        rec.cells.add(cell)
    }

    private fun maybeFollower(mac: String, rec: Rec, nowMs: Long) {
        if (phoneSpreadMeters() < PHONE_MOVE_M) return
        val isFlagged = mac in flagged
        val minBuckets = if (isFlagged) MIN_BUCKETS_FLAGGED else MIN_BUCKETS
        val minCells = if (isFlagged) MIN_CELLS_FLAGGED else MIN_CELLS
        val minSpan = if (isFlagged) MIN_SPAN_M_FLAGGED else MIN_SPAN_M
        val debounce = if (isFlagged) DEBOUNCE_MS_FLAGGED else DEBOUNCE_MS

        if (rec.buckets.size < minBuckets) return
        if (rec.cells.size < minCells) return
        if (cellSpanMeters(rec.cells) < minSpan) return

        val last = lastAlertMs[mac] ?: 0L
        if (nowMs - last < debounce) return
        lastAlertMs[mac] = nowMs

        val minutes = max(1L, (rec.lastSeenMs - rec.firstSeenMs) / 60_000L)
        followerAlert?.invoke(FollowerAlert(mac, rec.plainName, rec.count, minutes, isFlagged))
    }

    /** Max distance across the phone's recent GPS history (bounding-box diagonal). */
    private fun phoneSpreadMeters(): Double {
        if (phonePos.size < 2) return 0.0
        var minLat = Double.MAX_VALUE; var maxLat = -Double.MAX_VALUE
        var minLng = Double.MAX_VALUE; var maxLng = -Double.MAX_VALUE
        for (p in phonePos) {
            if (p[0] < minLat) minLat = p[0]; if (p[0] > maxLat) maxLat = p[0]
            if (p[1] < minLng) minLng = p[1]; if (p[1] > maxLng) maxLng = p[1]
        }
        return distanceMeters(minLat, minLng, maxLat, maxLng)
    }

    private fun cellSpanMeters(cells: Collection<GeoCell>): Double {
        if (cells.size < 2) return 0.0
        var minLat = Double.MAX_VALUE; var maxLat = -Double.MAX_VALUE
        var minLng = Double.MAX_VALUE; var maxLng = -Double.MAX_VALUE
        for (c in cells) {
            val lat = c.latE4 / 1e4; val lng = c.lngE4 / 1e4
            if (lat < minLat) minLat = lat; if (lat > maxLat) maxLat = lat
            if (lng < minLng) minLng = lng; if (lng > maxLng) maxLng = lng
        }
        return distanceMeters(minLat, minLng, maxLat, maxLng)
    }

    /** Equirectangular approximation — plenty accurate at these short ranges. */
    private fun distanceMeters(lat1: Double, lng1: Double, lat2: Double, lng2: Double): Double {
        val meanLatRad = Math.toRadians((lat1 + lat2) / 2.0)
        val dLat = (lat2 - lat1) * 111_320.0
        val dLng = (lng2 - lng1) * 111_320.0 * cos(meanLatRad)
        return Math.hypot(dLat, dLng)
    }

    private fun pruneRecs(nowMs: Long) {
        val cutoff = nowMs - REC_TTL_MS
        recs.entries.removeAll { it.value.lastSeenMs < cutoff }
    }

    private fun maybeRecompute(nowMs: Long) {
        if (nowMs - lastRecomputeMs < RECOMPUTE_THROTTLE_MS) return
        lastRecomputeMs = nowMs
        recompute()
    }

    private fun recompute() {
        val list = recs.entries.map { (mac, r) ->
            DeviceSummary(
                mac = mac,
                plainName = r.plainName,
                firstSeenMs = r.firstSeenMs,
                lastSeenMs = r.lastSeenMs,
                timesSeen = r.count,
                lastRssi = r.lastRssi,
                distinctLocations = r.cells.size,
                distinctTimeBuckets = r.buckets.size,
                mark = when {
                    mac in mine -> DeviceMark.MINE
                    mac in flagged -> DeviceMark.FLAGGED
                    else -> DeviceMark.NONE
                },
                lastPhoneLat = r.lastPhoneLat,
                lastPhoneLng = r.lastPhoneLng,
            )
        }.sortedByDescending { it.lastSeenMs }
        _summaries.value = list
    }

    /** Test/utility hook. */
    @Suppress("unused")
    fun reset() {
        recs.clear(); phonePos.clear(); lastAlertMs.clear()
        _summaries.value = emptyList()
    }
}
