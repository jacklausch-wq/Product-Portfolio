package com.heimdall.sensor.data

import androidx.room.Entity
import androidx.room.Index
import androidx.room.PrimaryKey

/**
 * One suspected surveillance camera / DVR discovered on a network the phone is legitimately
 * joined to (or a corroborating BLE camera-vendor advertisement).
 *
 * IMPORTANT: these rows are ON-DEVICE ONLY. Unlike [SignalEntity] they are never mapped to an
 * ingest DTO and never read by the upload worker — camera-detection results are deliberately
 * kept off the backend (no-exfil intent). The UI reads them; nothing else leaves the phone.
 */
@Entity(
    tableName = "camera_candidates",
    indices = [Index("networkTag"), Index("score")],
)
data class CameraCandidateEntity(
    /** Stable identifier: an IPv4 address for network hits, a BLE MAC for radio hits,
     *  or "mdns:<instance>" when only an unresolved mDNS service was seen. */
    @PrimaryKey val id: String,

    /** "NET" (subnet sweep) or "BLE" (advertisement) — drives weighting + UI grouping. */
    val kind: String,

    /** 0..100 compound confidence. >=50 "likely camera", >=80 "confirmed". */
    val score: Int,

    /** Human-readable, "|"-joined list of every signal that contributed to the score
     *  (transparency: the user judges false positives). */
    val matchedSignals: String,

    val firstSeen: Long,
    val lastSeen: Long,

    /** SSID|BSSID for network hits; coarse "loc:lat,lng" (~100 m) for BLE hits. */
    val networkTag: String?,

    /** Best-effort vendor / model string for the list row (e.g. "Hikvision DS-2CD…"). */
    val label: String? = null,

    val dismissed: Boolean = false,
    val whitelisted: Boolean = false,
)
