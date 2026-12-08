package com.heimdall.sensor.opendroneid

/**
 * A merged, upload-ready Remote ID detection assembled from one or more ODID messages
 * received from a single broadcasting device. Maps directly onto the backend `drone` object.
 */
data class DroneDetection(
    val macAddress: String,        // BLE source address the advert arrived on
    val serial: String,            // drone_serial (falls back to a MAC-derived id)
    val idType: String,
    val uaType: String,            // human label, e.g. "Helicopter/Multirotor"
    val droneLat: Double,
    val droneLng: Double,
    val altitudeM: Double?,        // geodetic (MSL) altitude
    val heightM: Double?,          // ODID Height field — how high off the reference plane (null if not broadcast)
    val heightAgl: Boolean?,       // true = above ground (HeightType 1), false = above takeoff (0), null if no Height
    val pilotLat: Double?,
    val pilotLng: Double?,
    val speedMps: Double?,
    val speedVerticalMps: Double?, // climb/descent rate when broadcast
    val headingDeg: Double?,       // track over ground 0..359 (361/None = unknown)
    val operatorId: String?,       // Operator ID message — typically the FAA/CAA registration
    val selfIdDesc: String?,       // Self ID free-text the operator configured, if any
    val rssi: Int?,
    val detectedAtMs: Long,
) {
    val hasPilot: Boolean get() = pilotLat != null && pilotLng != null

    /** Manufacturer decoded from the CTA-2063-A serial prefix (null when unknown). */
    val make: String? get() = DroneIntel.manufacturer(serial)

    /** "DJI Helicopter/Multirotor" — the honest make + airframe-class line. */
    val makeLine: String get() = DroneIntel.makeLine(serial, uaType)
}
