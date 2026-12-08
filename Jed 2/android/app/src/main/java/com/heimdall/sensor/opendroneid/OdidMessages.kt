package com.heimdall.sensor.opendroneid

/**
 * ASTM F3411 / OpenDroneID message model.
 *
 * Reference: ASTM F3411-22a "Standard Specification for Remote ID and Tracking" and the
 * OpenDroneID message spec (https://github.com/opendroneid/opendroneid-core-c).
 *
 * A message is 25 bytes: byte 0 is the header (MessageType high nibble | ProtocolVersion
 * low nibble); bytes 1..24 are the message-specific body.
 */

/** High nibble of the message header byte. */
enum class OdidMessageType(val code: Int) {
    BASIC_ID(0x0),
    LOCATION(0x1),
    AUTH(0x2),
    SELF_ID(0x3),
    SYSTEM(0x4),
    OPERATOR_ID(0x5),
    MESSAGE_PACK(0xF),
    UNKNOWN(-1);

    companion object {
        fun from(code: Int): OdidMessageType = entries.firstOrNull { it.code == code } ?: UNKNOWN
    }
}

/** Basic ID: the kind of identifier carried in the UAS ID field. */
enum class OdidIdType(val code: Int, val label: String) {
    NONE(0, "None"),
    SERIAL_NUMBER(1, "Serial Number (CTA-2063-A)"),
    CAA_REGISTRATION(2, "CAA Registration ID"),
    UTM_ASSIGNED(3, "UTM (UUID)"),
    SPECIFIC_SESSION(4, "Specific Session ID"),
    UNKNOWN(-1, "Unknown");

    companion object {
        fun from(code: Int): OdidIdType = entries.firstOrNull { it.code == code } ?: UNKNOWN
    }
}

/** Unmanned-aircraft type (Basic ID low nibble). Label matches the backend `ua_type` strings. */
enum class OdidUaType(val code: Int, val label: String) {
    NONE(0, "None"),
    AEROPLANE(1, "Aeroplane/Fixed wing"),
    HELICOPTER_MULTIROTOR(2, "Helicopter/Multirotor"),
    GYROPLANE(3, "Gyroplane"),
    HYBRID_LIFT(4, "Hybrid Lift"),
    ORNITHOPTER(5, "Ornithopter"),
    GLIDER(6, "Glider"),
    KITE(7, "Kite"),
    FREE_BALLOON(8, "Free Balloon"),
    CAPTIVE_BALLOON(9, "Captive Balloon"),
    AIRSHIP(10, "Airship"),
    FREE_FALL_PARACHUTE(11, "Free Fall/Parachute"),
    ROCKET(12, "Rocket"),
    TETHERED_POWERED(13, "Tethered Powered Aircraft"),
    GROUND_OBSTACLE(14, "Ground Obstacle"),
    OTHER(15, "Other");

    companion object {
        fun from(code: Int): OdidUaType = entries.firstOrNull { it.code == code } ?: OTHER
    }
}

/** Sentinel used when a numeric field carries no valid value. */
const val ODID_UNKNOWN = Double.NaN

sealed interface OdidMessage {
    val type: OdidMessageType
}

data class BasicIdMessage(
    val idType: OdidIdType,
    val uaType: OdidUaType,
    val uasId: String,
) : OdidMessage {
    override val type = OdidMessageType.BASIC_ID
}

data class LocationMessage(
    val operationalStatus: Int,
    val heightType: Int,
    val directionDeg: Double,        // 0..359, ODID_UNKNOWN if not broadcast
    val speedHorizontalMps: Double,  // ODID_UNKNOWN if not broadcast
    val speedVerticalMps: Double,
    val latitude: Double,            // decimal degrees
    val longitude: Double,           // decimal degrees
    val pressureAltitudeM: Double,
    val geodeticAltitudeM: Double,
    val heightAglM: Double,
    val timestampTenths: Int,        // tenths of a second since the hour
) : OdidMessage {
    override val type = OdidMessageType.LOCATION

    /** True when the lat/lng is a plausible fix (not the 0,0 "no data" sentinel). */
    val hasValidPosition: Boolean
        get() = latitude in -90.0..90.0 && longitude in -180.0..180.0 &&
            !(latitude == 0.0 && longitude == 0.0)
}

data class SystemMessage(
    val operatorLocationType: Int,
    val classificationType: Int,
    val operatorLatitude: Double,    // pilot / control-station latitude
    val operatorLongitude: Double,   // pilot / control-station longitude
    val areaCount: Int,
    val areaRadiusM: Int,
    val operatorAltitudeGeoM: Double,
) : OdidMessage {
    override val type = OdidMessageType.SYSTEM

    val hasValidOperatorPosition: Boolean
        get() = operatorLatitude in -90.0..90.0 && operatorLongitude in -180.0..180.0 &&
            !(operatorLatitude == 0.0 && operatorLongitude == 0.0)
}

data class SelfIdMessage(
    val descriptionType: Int,
    val description: String,
) : OdidMessage {
    override val type = OdidMessageType.SELF_ID
}

data class OperatorIdMessage(
    val operatorIdType: Int,
    val operatorId: String,
) : OdidMessage {
    override val type = OdidMessageType.OPERATOR_ID
}

/** Any message we recognize the header of but do not fully decode yet (e.g. AUTH). */
data class RawOdidMessage(
    override val type: OdidMessageType,
    val body: ByteArray,
) : OdidMessage {
    override fun equals(other: Any?) =
        other is RawOdidMessage && type == other.type && body.contentEquals(other.body)

    override fun hashCode() = 31 * type.hashCode() + body.contentHashCode()
}
