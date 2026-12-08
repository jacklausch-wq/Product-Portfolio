package com.heimdall.sensor.ui

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.content.ContextCompat

/** Central definition of the runtime permissions the sensor needs, keyed by SDK level. */
object Permissions {

    /** Runtime (dangerous) permissions we must request. Install-time perms
     *  (INTERNET, ACCESS_WIFI_STATE, CHANGE_WIFI_STATE, ACCESS_NETWORK_STATE, VIBRATE,
     *  FOREGROUND_SERVICE[_LOCATION]) are granted at install and are not listed here. */
    val required: Array<String>
        get() {
            val perms = mutableListOf(
                Manifest.permission.ACCESS_FINE_LOCATION,
                Manifest.permission.ACCESS_COARSE_LOCATION,
                Manifest.permission.BLUETOOTH_SCAN,
            )
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                perms += Manifest.permission.NEARBY_WIFI_DEVICES
                perms += Manifest.permission.POST_NOTIFICATIONS
            }
            return perms.toTypedArray()
        }

    /** Short human rationale per permission, shown on the gate screen. */
    val rationale: Map<String, String> = mapOf(
        Manifest.permission.ACCESS_FINE_LOCATION to
            "Stamp every captured signal with a precise GPS position.",
        Manifest.permission.ACCESS_COARSE_LOCATION to
            "Fallback location when a precise fix is unavailable.",
        Manifest.permission.BLUETOOTH_SCAN to
            "Scan BLE advertisements — including OpenDroneID Remote ID drone beacons.",
        Manifest.permission.NEARBY_WIFI_DEVICES to
            "Run Wi-Fi scans on Android 13+ without coarse-location coupling.",
        Manifest.permission.POST_NOTIFICATIONS to
            "Show the persistent scan notification and high-priority drone alerts.",
    )

    fun allGranted(context: Context): Boolean =
        required.all {
            ContextCompat.checkSelfPermission(context, it) == PackageManager.PERMISSION_GRANTED
        }

    fun missing(context: Context): List<String> =
        required.filter {
            ContextCompat.checkSelfPermission(context, it) != PackageManager.PERMISSION_GRANTED
        }
}
