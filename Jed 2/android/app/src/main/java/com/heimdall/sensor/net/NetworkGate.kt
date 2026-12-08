package com.heimdall.sensor.net

import android.content.Context
import android.net.ConnectivityManager
import android.net.NetworkCapabilities

/**
 * The hard upload gate, level (b) of the two-level constraint. Default policy is Wi-Fi-only:
 * even if WorkManager Constraints are loosened, uploads never ride cellular. Fleet mode
 * (the "Upload over cellular" setting) explicitly widens the gate to any internet-validated
 * network via [isUploadAllowed].
 */
object NetworkGate {

    fun isOnWifi(context: Context): Boolean {
        val cm = context.getSystemService(Context.CONNECTIVITY_SERVICE) as? ConnectivityManager
            ?: return false
        val network = cm.activeNetwork ?: return false
        val caps = cm.getNetworkCapabilities(network) ?: return false
        val isWifi = caps.hasTransport(NetworkCapabilities.TRANSPORT_WIFI)
        val notCellular = !caps.hasTransport(NetworkCapabilities.TRANSPORT_CELLULAR)
        val hasInternet = caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
        return isWifi && notCellular && hasInternet
    }

    /** Any active network with validated internet (Wi-Fi, cellular, ethernet). */
    fun isOnline(context: Context): Boolean {
        val cm = context.getSystemService(Context.CONNECTIVITY_SERVICE) as? ConnectivityManager
            ?: return false
        val network = cm.activeNetwork ?: return false
        val caps = cm.getNetworkCapabilities(network) ?: return false
        return caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
    }

    /** The effective gate: Wi-Fi always passes; anything else only when the user opted in. */
    fun isUploadAllowed(context: Context, allowCellular: Boolean): Boolean =
        if (allowCellular) isOnline(context) else isOnWifi(context)
}
