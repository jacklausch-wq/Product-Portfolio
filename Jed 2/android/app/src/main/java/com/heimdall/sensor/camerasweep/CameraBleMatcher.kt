package com.heimdall.sensor.camerasweep

/**
 * Pure matcher for the BLE path (§3). Given the advertised name, manufacturer company IDs and
 * service UUIDs of an advertisement, returns a camera-vendor match or null. Kept pure so the
 * scanner just feeds it raw fields.
 */
object CameraBleMatcher {

    fun match(
        deviceName: String?,
        manufacturerCompanyIds: Set<Int>,
        serviceUuids: List<String>,
    ): BleCameraMatch? {
        // 1) Advertised local-name substring — the most reliable BLE signal.
        val lcName = deviceName?.lowercase()
        if (lcName != null) {
            CameraSignatures.BLE_NAME_KEYWORDS.firstOrNull { lcName.contains(it) }?.let {
                return BleCameraMatch(
                    vendor = it.replaceFirstChar { c -> c.uppercase() },
                    reason = "name \"$deviceName\"",
                )
            }
        }
        // 2) Bluetooth SIG company id (best-effort; low weight since some IDs are broad).
        manufacturerCompanyIds.firstOrNull { it in CameraSignatures.BLE_COMPANY_IDS }?.let { id ->
            return BleCameraMatch(
                vendor = CameraSignatures.BLE_COMPANY_IDS.getValue(id),
                reason = "manufacturer id 0x%04X".format(id),
            )
        }
        // 3) Vendor keyword surfacing inside a 128-bit service UUID (rare, best-effort).
        val uuidBlob = serviceUuids.joinToString(" ").lowercase()
        CameraSignatures.BLE_NAME_KEYWORDS.firstOrNull { uuidBlob.contains(it) }?.let {
            return BleCameraMatch(
                vendor = it.replaceFirstChar { c -> c.uppercase() },
                reason = "service UUID vendor hint",
            )
        }
        return null
    }
}
