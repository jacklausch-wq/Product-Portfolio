package com.heimdall.sensor.scan

import android.annotation.SuppressLint
import android.content.Context
import android.telephony.CellInfo
import android.telephony.CellInfoGsm
import android.telephony.CellInfoLte
import android.telephony.CellInfoNr
import android.telephony.CellInfoWcdma
import android.telephony.CellIdentityNr
import android.telephony.CellSignalStrengthNr
import android.telephony.TelephonyManager
import android.util.Log
import com.heimdall.sensor.data.SignalEntity
import com.heimdall.sensor.data.SignalRepository
import com.heimdall.sensor.location.LocationProvider
import com.heimdall.sensor.nowIso
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.launch
import kotlin.math.abs

/**
 * Cellular scanner. Snapshots `TelephonyManager.getAllCellInfo()` on demand and records
 * each visible cell (serving + neighbors) as a CELL signal: cell id, TAC/LAC, dBm and RAT.
 */
class CellScanner(
    private val context: Context,
    private val repo: SignalRepository,
    private val location: LocationProvider,
    private val scope: CoroutineScope,
) {
    private val tm =
        context.applicationContext.getSystemService(Context.TELEPHONY_SERVICE) as TelephonyManager

    /**
     * Per-cell-id dedup cache: cellId -> (lastLoggedEpochMs, lastRssi). Mirrors [BleScanner]/
     * [WifiScanner]: a cell is re-logged only once its dedup window elapses or its dBm moves
     * materially. This trims the redundant serving/neighbor snapshots taken every scan tick.
     */
    private val lastLogged = java.util.concurrent.ConcurrentHashMap<String, Pair<Long, Int>>()

    @Volatile
    private var lastPruneMs = 0L

    @SuppressLint("MissingPermission")
    fun scanOnce() {
        val fix = location.current() ?: return
        val infos: List<CellInfo> = try {
            tm.allCellInfo ?: emptyList()
        } catch (e: SecurityException) {
            Log.w(TAG, "getAllCellInfo denied: ${e.message}")
            return
        }
        if (infos.isEmpty()) return

        val capturedAt = nowIso()
        val nowMs = System.currentTimeMillis()
        val accuracy = fix.accuracyM?.toDouble()
        maybePrune(nowMs)
        scope.launch {
            for (info in infos) {
                parse(info)?.let { partial ->
                    if (shouldLogCell(partial.hardwareMac, partial.rssi, nowMs)) {
                        repo.insert(
                            partial.copy(
                                capturedAt = capturedAt,
                                phoneLat = fix.lat,
                                phoneLng = fix.lng,
                                locationAccuracyM = accuracy,
                            ),
                        )
                    }
                }
            }
        }
    }

    /**
     * Returns true (and refreshes the cache) when this cell id should be logged: it is new, its
     * dedup window elapsed, or its dBm changed by at least [RSSI_DELTA_DB]. A null cell id always
     * logs (can't dedup); a null dBm is treated as 0.
     */
    private fun shouldLogCell(cellId: String?, rssi: Int?, nowMs: Long): Boolean {
        if (cellId == null) return true
        val level = rssi ?: 0
        val prev = lastLogged[cellId]
        if (prev == null ||
            nowMs - prev.first >= DEDUP_WINDOW_MS ||
            abs(level - prev.second) >= RSSI_DELTA_DB
        ) {
            lastLogged[cellId] = nowMs to level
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

    /** Returns a partially-filled entity (location/time added by the caller), or null if unsupported. */
    private fun parse(info: CellInfo): SignalEntity? = when (info) {
        is CellInfoLte -> {
            val id = info.cellIdentity
            base(
                type = "LTE",
                cellId = id.ci.toString(),
                rssi = info.cellSignalStrength.dbm,
                frequencyMhz = null,
                extra = mapOf(
                    "rat" to "LTE",
                    "tac" to id.tac,
                    "pci" to id.pci,
                    "earfcn" to id.earfcn,
                    "mcc" to id.mccString,
                    "mnc" to id.mncString,
                    "registered" to info.isRegistered,
                ),
            )
        }

        is CellInfoNr -> {
            val id = info.cellIdentity as? CellIdentityNr
            val ss = info.cellSignalStrength as? CellSignalStrengthNr
            base(
                type = "5G_NR",
                cellId = id?.nci?.toString(),
                rssi = ss?.dbm,
                frequencyMhz = null,
                extra = mapOf(
                    "rat" to "NR",
                    "tac" to id?.tac,
                    "pci" to id?.pci,
                    "nrarfcn" to id?.nrarfcn,
                    "mcc" to id?.mccString,
                    "mnc" to id?.mncString,
                    "registered" to info.isRegistered,
                ),
            )
        }

        is CellInfoWcdma -> {
            val id = info.cellIdentity
            base(
                type = "WCDMA",
                cellId = id.cid.toString(),
                rssi = info.cellSignalStrength.dbm,
                frequencyMhz = null,
                extra = mapOf(
                    "rat" to "WCDMA",
                    "lac" to id.lac,
                    "psc" to id.psc,
                    "uarfcn" to id.uarfcn,
                    "mcc" to id.mccString,
                    "mnc" to id.mncString,
                    "registered" to info.isRegistered,
                ),
            )
        }

        is CellInfoGsm -> {
            val id = info.cellIdentity
            base(
                type = "GSM",
                cellId = id.cid.toString(),
                rssi = info.cellSignalStrength.dbm,
                frequencyMhz = null,
                extra = mapOf(
                    "rat" to "GSM",
                    "lac" to id.lac,
                    "arfcn" to id.arfcn,
                    "mcc" to id.mccString,
                    "mnc" to id.mncString,
                    "registered" to info.isRegistered,
                ),
            )
        }

        else -> null
    }

    private fun base(
        type: String,
        cellId: String?,
        rssi: Int?,
        frequencyMhz: Int?,
        extra: Map<String, Any?>,
    ): SignalEntity = SignalEntity(
        capturedAt = "",          // filled by caller
        phoneLat = 0.0,
        phoneLng = 0.0,
        locationAccuracyM = null,
        signalType = "CELL",
        hardwareMac = cellId,
        entityName = type,
        rssi = rssi,
        frequencyMhz = frequencyMhz,
        rawPayload = extra,
    )

    private companion object {
        const val TAG = "CellScanner"

        /** A given cell id is logged at most once per this window unless its dBm shifts. */
        const val DEDUP_WINDOW_MS = 60_000L

        /** Minimum dBm change that forces a re-log inside the dedup window. */
        const val RSSI_DELTA_DB = 10
    }
}
