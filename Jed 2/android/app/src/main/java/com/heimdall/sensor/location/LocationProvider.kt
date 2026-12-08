package com.heimdall.sensor.location

import android.annotation.SuppressLint
import android.content.Context
import android.os.Looper
import com.google.android.gms.location.FusedLocationProviderClient
import com.google.android.gms.location.LocationCallback
import com.google.android.gms.location.LocationRequest
import com.google.android.gms.location.LocationResult
import com.google.android.gms.location.LocationServices
import com.google.android.gms.location.Priority
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

/**
 * Wraps FusedLocationProviderClient. Keeps the latest [PhoneFix] hot so scanners can stamp
 * each hit with the phone's current GPS position, accuracy and time.
 *
 * Caller MUST hold ACCESS_FINE/COARSE_LOCATION before calling [start]; the foreground
 * service verifies this. [start]/[stop] are annotated @SuppressLint because the permission
 * is enforced upstream at the service boundary.
 */
class LocationProvider(context: Context) {

    private val client: FusedLocationProviderClient =
        LocationServices.getFusedLocationProviderClient(context.applicationContext)

    private val _fix = MutableStateFlow<PhoneFix?>(null)
    val fix: StateFlow<PhoneFix?> = _fix.asStateFlow()

    private val callback = object : LocationCallback() {
        override fun onLocationResult(result: LocationResult) {
            result.lastLocation?.let { publish(it.latitude, it.longitude, it.accuracy, it.time) }
        }
    }

    @SuppressLint("MissingPermission")
    fun start() {
        // HIGH_ACCURACY at a fast cadence with tight max age/batch delay so each detection is
        // stamped with a CURRENT fix while the operator is moving, not a stale last-known position.
        val request = LocationRequest.Builder(Priority.PRIORITY_HIGH_ACCURACY, UPDATE_INTERVAL_MS)
            .setMinUpdateIntervalMillis(FASTEST_INTERVAL_MS)
            .setMaxUpdateAgeMillis(MAX_UPDATE_AGE_MS)     // never hand us a fix older than this
            .setMaxUpdateDelayMillis(MAX_UPDATE_DELAY_MS) // no batching — deliver as they arrive
            .setWaitForAccurateLocation(false)
            .build()
        client.requestLocationUpdates(request, callback, Looper.getMainLooper())
        // Seed immediately with the last known fix so early scans aren't dropped.
        client.lastLocation.addOnSuccessListener { loc ->
            loc?.let { publish(it.latitude, it.longitude, it.accuracy, it.time) }
        }
    }

    fun stop() {
        client.removeLocationUpdates(callback)
    }

    /** Latest known fix, or null until the first GPS update lands. */
    fun current(): PhoneFix? = _fix.value

    private fun publish(lat: Double, lng: Double, accuracy: Float, timeMs: Long) {
        _fix.value = PhoneFix(lat, lng, accuracy.takeIf { it > 0f }, timeMs)
    }

    private companion object {
        const val UPDATE_INTERVAL_MS = 2_000L    // desired update cadence (~2 s)
        const val FASTEST_INTERVAL_MS = 1_000L   // accept updates as fast as ~1 s
        const val MAX_UPDATE_AGE_MS = 2_000L     // reject fixes older than ~2 s (stay current when moving)
        const val MAX_UPDATE_DELAY_MS = 2_000L   // cap batching so deliveries aren't deferred
    }
}
