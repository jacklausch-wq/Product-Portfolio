package com.heimdall.sensor.opendroneid

import org.junit.Assert.assertEquals
import org.junit.Test

/** Vectors shared with the desktop TypeScript implementation (verified with Python hmac). */
class RidHashTest {

    @Test
    fun djiSerialKeepsManufacturerPrefix() {
        assertEquals("1581-c0d334f91ece", RidHash.serial("1581F5FKD229400EBB4R"))
    }

    @Test
    fun serialIsCaseInsensitive() {
        assertEquals("1581-c0d334f91ece", RidHash.serial("1581f5fkd229400ebb4r"))
    }

    @Test
    fun unknownManufacturerGetsRidPrefix() {
        assertEquals("RID-cbe599d6ff00", RidHash.serial("FA3ABCDEFG"))
    }

    @Test
    fun macFallbackIsHashed() {
        assertEquals("RID-865f9defc23b", RidHash.serial("BLE:AA:BB:CC:DD:EE:FF"))
    }

    @Test
    fun operatorIdIsHashed() {
        assertEquals("OP-73938ed93e34", RidHash.operator("FAA-ABC123XYZ"))
    }

    @Test
    fun hashingIsIdempotent() {
        assertEquals("1581-c0d334f91ece", RidHash.serial("1581-c0d334f91ece"))
        assertEquals("OP-73938ed93e34", RidHash.operator("OP-73938ed93e34"))
        assertEquals("RID-865f9defc23b", RidHash.serial("  RID-865f9defc23b "))
    }

    @Test
    fun hashedDjiSerialStillResolvesMake() {
        assertEquals("DJI", DroneIntel.manufacturer(RidHash.serial("1581F5FKD229400EBB4R")))
    }
}
