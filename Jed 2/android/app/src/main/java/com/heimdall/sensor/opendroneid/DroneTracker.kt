package com.heimdall.sensor.opendroneid

import java.util.concurrent.ConcurrentHashMap

/**
 * Bluetooth 4 Legacy advertising sends ONE ODID message per frame, cycling through
 * message types. To emit a complete detection we must remember, per broadcasting device,
 * the most recent Basic-ID (serial + UA type), Location (position/vector) and System
 * (operator/pilot location) messages and merge them.
 *
 * A detection is produced whenever we have a valid position (from a Location message),
 * enriched with whatever identity / pilot data we have accumulated for that device.
 */
class DroneTracker(
    private val sessionTtlMs: Long = 5 * 60_000L,   // forget a device after 5 min of silence
) {

    private class Session {
        var serial: String? = null
        var idType: String = OdidIdType.UNKNOWN.label
        var uaType: String = OdidUaType.NONE.label
        var lastLocation: LocationMessage? = null
        var lastSystem: SystemMessage? = null
        var operatorId: String? = null
        var selfIdDesc: String? = null
        var lastSeenMs: Long = 0
    }

    private val sessions = ConcurrentHashMap<String, Session>()

    /**
     * Feed the messages decoded from one advertisement.
     * @return a merged [DroneDetection] when enough is known to plot the aircraft, else null.
     */
    fun onMessages(
        macAddress: String,
        rssi: Int?,
        messages: List<OdidMessage>,
        nowMs: Long = System.currentTimeMillis(),
    ): DroneDetection? {
        if (messages.isEmpty()) return null
        pruneExpired(nowMs)

        val session = sessions.getOrPut(macAddress) { Session() }
        session.lastSeenMs = nowMs

        for (msg in messages) {
            when (msg) {
                is BasicIdMessage -> {
                    if (msg.uasId.isNotBlank()) session.serial = msg.uasId
                    session.idType = msg.idType.label
                    if (msg.uaType != OdidUaType.NONE) session.uaType = msg.uaType.label
                }
                is LocationMessage -> if (msg.hasValidPosition) session.lastLocation = msg
                is SystemMessage -> if (msg.hasValidOperatorPosition) session.lastSystem = msg
                is OperatorIdMessage ->
                    if (msg.operatorId.isNotBlank()) session.operatorId = msg.operatorId
                is SelfIdMessage ->
                    if (msg.description.isNotBlank()) session.selfIdDesc = msg.description
                else -> Unit // Auth — carried in raw payload, not merged here
            }
        }

        val loc = session.lastLocation ?: return null   // no plottable position yet
        val sys = session.lastSystem
        // backend requires a non-null serial. PRIVACY CHOKE POINT: the raw RID (or MAC fallback)
        // and operator ID are hashed here, so nothing downstream (UI, alerts, Room, uploads) ever
        // sees a raw Remote ID. The raw values live only in this in-memory session.
        val serial = RidHash.serial(session.serial ?: "BLE:$macAddress")
        val operatorId = session.operatorId?.let { RidHash.operator(it) }

        // ODID Height: raw 0 decodes to -1000 m (the "no data" floor) — treat that as not broadcast.
        val heightM = loc.heightAglM.takeUnless { it.isNaN() || it <= -1000.0 }
        val heightAgl = if (heightM != null) loc.heightType == 1 else null

        return DroneDetection(
            macAddress = macAddress,
            serial = serial,
            idType = session.idType,
            uaType = session.uaType,
            droneLat = loc.latitude,
            droneLng = loc.longitude,
            altitudeM = loc.geodeticAltitudeM.takeUnless { it.isNaN() },
            heightM = heightM,
            heightAgl = heightAgl,
            pilotLat = sys?.operatorLatitude,
            pilotLng = sys?.operatorLongitude,
            speedMps = loc.speedHorizontalMps.takeUnless { it.isNaN() },
            speedVerticalMps = loc.speedVerticalMps.takeUnless { it.isNaN() },
            headingDeg = loc.directionDeg.takeUnless { it.isNaN() },
            operatorId = operatorId,
            selfIdDesc = session.selfIdDesc,
            rssi = rssi,
            detectedAtMs = nowMs,
        )
    }

    private fun pruneExpired(nowMs: Long) {
        val cutoff = nowMs - sessionTtlMs
        sessions.entries.removeAll { it.value.lastSeenMs < cutoff }
    }
}
