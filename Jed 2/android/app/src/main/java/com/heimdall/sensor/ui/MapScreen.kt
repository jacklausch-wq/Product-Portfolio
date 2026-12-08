package com.heimdall.sensor.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.MyLocation
import androidx.compose.material.icons.filled.ZoomOutMap
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.SmallFloatingActionButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.core.content.ContextCompat
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.heimdall.sensor.R
import com.heimdall.sensor.intel.proximityRadiusMeters
import com.heimdall.sensor.intel.proximityWord
import com.heimdall.sensor.location.PhoneFix
import com.heimdall.sensor.opendroneid.DroneDetection
import com.heimdall.sensor.opendroneid.DroneIntel
import com.heimdall.sensor.ui.theme.BrandAmber
import com.heimdall.sensor.ui.theme.BrandBlue
import com.heimdall.sensor.ui.theme.BrandRed
import org.osmdroid.events.MapEventsReceiver
import org.osmdroid.tileprovider.tilesource.TileSourceFactory
import org.osmdroid.util.BoundingBox
import org.osmdroid.util.GeoPoint
import org.osmdroid.views.MapView
import org.osmdroid.views.overlay.MapEventsOverlay
import org.osmdroid.views.overlay.Marker
import org.osmdroid.views.overlay.infowindow.InfoWindow
import kotlin.math.abs
import kotlin.math.cos

private const val FOCUS_ZOOM = 17.0

/**
 * osmdroid map. Draws the phone position plus a distinct marker for every detected drone and
 * its pilot (when the System message broadcast a control-station location).
 *
 * The camera is NOT slaved to the phone: it centers once (on the focused drone when opened via
 * "Show on map", otherwise on the first GPS fix) and then leaves panning to the user. Floating
 * buttons recenter on the phone or fit every drone + pilot in view.
 */
@Composable
fun MapScreen(
    vm: AppViewModel,
    modifier: Modifier = Modifier,
    focusSerial: String? = null,
    onFocusConsumed: () -> Unit = {},
) {
    val context = LocalContext.current
    val fix by vm.phoneFix.collectAsStateWithLifecycle()
    val detections by vm.detections.collectAsStateWithLifecycle()
    val devices by vm.deviceSummaries.collectAsStateWithLifecycle()

    val mapView = remember {
        MapView(context).apply {
            setTileSource(TileSourceFactory.MAPNIK)   // switch to an offline XYZ archive for field use
            setMultiTouchControls(true)
            controller.setZoom(16.0)
        }
    }
    // Serial whose info window is open; kept outside Compose state so reopening it after an
    // overlay rebuild doesn't trigger recomposition.
    val openInfo = remember { arrayOfNulls<String>(1) }
    var centered by remember { mutableStateOf(false) }

    // osmdroid MapView is a plain View — drive its lifecycle manually.
    DisposableEffect(Unit) {
        mapView.onResume()
        onDispose { mapView.onDetach() }
    }

    // One-time initial centering: focused drone first, else the first phone fix.
    LaunchedEffect(fix != null, focusSerial, detections.isNotEmpty()) {
        if (centered) return@LaunchedEffect
        val focus = focusSerial?.let { s -> detections.firstOrNull { it.serial == s } }
        val f = fix
        when {
            focus != null -> {
                mapView.controller.setZoom(FOCUS_ZOOM)
                mapView.controller.setCenter(GeoPoint(focus.droneLat, focus.droneLng))
                openInfo[0] = focus.serial
                centered = true
                onFocusConsumed()
            }
            f != null -> {
                mapView.controller.setCenter(GeoPoint(f.lat, f.lng))
                centered = true
                if (focusSerial != null) onFocusConsumed()   // focused drone is gone; fall back
            }
        }
    }

    Box(modifier = modifier.fillMaxSize()) {
        AndroidView(
            factory = { mapView },
            modifier = Modifier.fillMaxSize(),
            update = { map -> rebuildOverlays(map, fix, detections, devices, openInfo) },
        )

        // ---- Legend ----
        Row(
            Modifier
                .align(Alignment.TopStart)
                .padding(8.dp),
            horizontalArrangement = Arrangement.spacedBy(6.dp),
        ) {
            LegendChip("You", BrandBlue)
            LegendChip("Drone", BrandRed)
            LegendChip("Pilot", BrandAmber)
        }

        // ---- Camera controls ----
        Column(
            Modifier
                .align(Alignment.BottomEnd)
                .padding(12.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            SmallFloatingActionButton(onClick = { fitAll(mapView, fix, detections) }) {
                Icon(Icons.Filled.ZoomOutMap, contentDescription = "Fit all drones")
            }
            SmallFloatingActionButton(onClick = {
                fix?.let { mapView.controller.animateTo(GeoPoint(it.lat, it.lng)) }
            }) {
                Icon(Icons.Filled.MyLocation, contentDescription = "Recenter on me")
            }
        }
    }
}

@Composable
private fun LegendChip(label: String, color: Color) {
    Surface(
        shape = RoundedCornerShape(12.dp),
        color = MaterialTheme.colorScheme.surface.copy(alpha = 0.9f),
        shadowElevation = 2.dp,
    ) {
        Row(
            Modifier.padding(horizontal = 8.dp, vertical = 4.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(5.dp),
        ) {
            Box(
                Modifier
                    .size(9.dp)
                    .clip(CircleShape)
                    .background(color),
            )
            Text(label, style = MaterialTheme.typography.labelSmall)
        }
    }
}

/** Zoom so the phone, every drone and every pilot are on screen. */
private fun fitAll(map: MapView, fix: PhoneFix?, detections: List<DroneDetection>) {
    val points = buildList {
        detections.forEach { d ->
            add(GeoPoint(d.droneLat, d.droneLng))
            if (d.hasPilot) add(GeoPoint(d.pilotLat!!, d.pilotLng!!))
        }
        fix?.let { add(GeoPoint(it.lat, it.lng)) }
    }
    when {
        points.isEmpty() -> Unit
        points.size == 1 -> {
            map.controller.setZoom(FOCUS_ZOOM)
            map.controller.animateTo(points.first())
        }
        else -> {
            val box = BoundingBox.fromGeoPoints(points)
            // Pad so markers aren't flush with the edges; guard a degenerate (co-located) box.
            if (box.latitudeSpan < 1e-5 && box.longitudeSpanWithDateLine < 1e-5) {
                map.controller.setZoom(FOCUS_ZOOM)
                map.controller.animateTo(points.first())
            } else {
                map.zoomToBoundingBox(box.increaseByScale(1.4f), true, 48)
            }
        }
    }
}

private fun rebuildOverlays(
    map: MapView,
    fix: PhoneFix?,
    detections: List<DroneDetection>,
    devices: List<com.heimdall.sensor.intel.DeviceSummary>,
    openInfo: Array<String?>,
) {
    InfoWindow.closeAllInfoWindowsOn(map)
    map.overlays.clear()

    // Tapping empty map closes any open info window.
    map.overlays.add(
        MapEventsOverlay(object : MapEventsReceiver {
            override fun singleTapConfirmedHelper(p: GeoPoint?): Boolean {
                InfoWindow.closeAllInfoWindowsOn(map)
                openInfo[0] = null
                return false
            }

            override fun longPressHelper(p: GeoPoint?): Boolean = false
        }),
    )

    fix?.let { f ->
        map.overlays.add(marker(map, GeoPoint(f.lat, f.lng), "You", null, R.drawable.ic_marker_phone))
    }

    // Nearby BLE devices seen in the last ~5 min. The phone can't triangulate, so each
    // marker sits at the phone position at detection, offset by a stable per-MAC bearing
    // and a radius scaled by signal strength so markers don't stack.
    val nowMs = System.currentTimeMillis()
    devices.asSequence()
        .filter { nowMs - it.lastSeenMs <= NEARBY_WINDOW_MS }
        .filter { it.lastPhoneLat != 0.0 || it.lastPhoneLng != 0.0 }
        .forEach { d ->
            val point = offsetPoint(d.lastPhoneLat, d.lastPhoneLng, d.mac, d.lastRssi)
            map.overlays.add(
                marker(map, point, "${d.plainName} — ${proximityWord(d.lastRssi)}", null, R.drawable.ic_marker_device),
            )
        }

    var reopen: Marker? = null
    detections.forEach { d ->
        val dronePoint = GeoPoint(d.droneLat, d.droneLng)
        // Track ray: project ~400 m along the broadcast track so you can see what
        // ground lies in the direction the drone is heading/pointing. (Remote ID
        // broadcasts course over ground, not camera yaw — see DroneIntel.)
        DroneIntel.validHeading(d.headingDeg)?.let { h ->
            val ray = org.osmdroid.views.overlay.Polyline(map).apply {
                setPoints(listOf(dronePoint, destinationPoint(d.droneLat, d.droneLng, h, 400.0)))
                outlinePaint.color = android.graphics.Color.argb(200, 240, 16, 0)
                outlinePaint.strokeWidth = 5f
                outlinePaint.pathEffect = android.graphics.DashPathEffect(floatArrayOf(18f, 12f), 0f)
                title = "${d.serial} ${DroneIntel.headingLine(d.headingDeg, d.speedMps)}"
            }
            map.overlays.add(ray)
        }
        if (d.hasPilot) {
            map.overlays.add(
                marker(map, GeoPoint(d.pilotLat!!, d.pilotLng!!), "Pilot of ${d.serial}", null, R.drawable.ic_marker_pilot),
            )
        }
        val snippet = buildList {
            fix?.let { f ->
                val dist = DroneIntel.distanceM(f.lat, f.lng, d.droneLat, d.droneLng)
                val dir = DroneIntel.compass(DroneIntel.bearingDeg(f.lat, f.lng, d.droneLat, d.droneLng))
                add("${DroneIntel.formatDistance(dist)} $dir of you")
            }
            d.heightM?.let { add("~%.0f m up".format(it)) }
            DroneIntel.headingLine(d.headingDeg, d.speedMps)?.let { add(it) }
            add(if (d.hasPilot) "pilot location broadcast" else "pilot not broadcast")
        }.joinToString("<br/>")
        val m = marker(map, dronePoint, "${d.makeLine}<br/>${d.serial}", snippet, R.drawable.ic_marker_drone)
        m.setOnMarkerClickListener { mk, _ ->
            InfoWindow.closeAllInfoWindowsOn(map)
            openInfo[0] = d.serial
            mk.showInfoWindow()
            true
        }
        map.overlays.add(m)   // drones last so they draw above pilots/devices
        if (openInfo[0] == d.serial) reopen = m
    }
    reopen?.showInfoWindow()
    map.invalidate()
}

private fun marker(map: MapView, point: GeoPoint, title: String, snippet: String?, iconRes: Int): Marker =
    Marker(map).apply {
        position = point
        setAnchor(Marker.ANCHOR_CENTER, Marker.ANCHOR_BOTTOM)
        this.title = title
        if (snippet != null) this.snippet = snippet
        icon = ContextCompat.getDrawable(map.context, iconRes)
    }

private const val NEARBY_WINDOW_MS = 5 * 60_000L

/** Project a point [distM] meters from (lat,lng) along [bearingDeg] (flat-earth approx, fine at 400 m). */
private fun destinationPoint(lat: Double, lng: Double, bearingDeg: Double, distM: Double): GeoPoint {
    val bearingRad = Math.toRadians(bearingDeg)
    val dLat = distM * cos(bearingRad) / 111_320.0
    val dLng = distM * Math.sin(bearingRad) / (111_320.0 * cos(Math.toRadians(lat)))
    return GeoPoint(lat + dLat, lng + dLng)
}

/**
 * Offset a device marker from the phone position by a stable bearing (derived from its MAC) and a
 * radius scaled by signal strength, so co-located devices spread out into a legible cluster.
 */
private fun offsetPoint(lat: Double, lng: Double, mac: String, rssi: Int?): GeoPoint {
    val bearingDeg = (abs(mac.hashCode()) % 360).toDouble()
    val bearingRad = Math.toRadians(bearingDeg)
    val radiusM = proximityRadiusMeters(rssi)
    val dNorthM = radiusM * cos(bearingRad)
    val dEastM = radiusM * Math.sin(bearingRad)
    val dLat = dNorthM / 111_320.0
    val dLng = dEastM / (111_320.0 * cos(Math.toRadians(lat)))
    return GeoPoint(lat + dLat, lng + dLng)
}
