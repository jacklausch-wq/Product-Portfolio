package com.heimdall.sensor.ui

import android.content.Intent
import android.net.Uri
import android.os.PowerManager
import android.provider.Settings
import androidx.compose.animation.animateContentSize
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Clear
import androidx.compose.material.icons.filled.ExpandLess
import androidx.compose.material.icons.filled.ExpandMore
import androidx.compose.material.icons.filled.Map
import androidx.compose.material.icons.filled.Search
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.heimdall.sensor.location.PhoneFix
import com.heimdall.sensor.opendroneid.DroneDetection
import com.heimdall.sensor.opendroneid.DroneIntel
import com.heimdall.sensor.ui.theme.BrandAmber
import com.heimdall.sensor.ui.theme.BrandGreen
import com.heimdall.sensor.ui.theme.BrandRed
import kotlinx.coroutines.delay
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/** How the drone list is ordered. */
private enum class DroneSort(val label: String) {
    NEAREST("Nearest"),
    NEWEST("Newest"),
    STRONGEST("Strongest signal"),
}

/** A drone not heard from for longer than this is drawn dimmed with a "last seen" label. */
private const val STALE_AFTER_MS = 60_000L

/**
 * The primary tab: a drone-centric search screen. Compact scan/upload status on top, then a
 * live-filtered, sortable list of every Remote ID drone heard this session. All IDs shown here
 * are already RID-hashed at the DroneTracker choke point.
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun DronesScreen(
    vm: AppViewModel,
    modifier: Modifier = Modifier,
    focusSerial: String? = null,
    onShowOnMap: (String) -> Unit = {},
) {
    val running by vm.running.collectAsStateWithLifecycle()
    val total by vm.totalBuffered.collectAsStateWithLifecycle()
    val fix by vm.phoneFix.collectAsStateWithLifecycle()
    val lastUpload by vm.lastUpload.collectAsStateWithLifecycle()
    val detections by vm.detections.collectAsStateWithLifecycle()

    var query by rememberSaveable { mutableStateOf("") }
    var sort by rememberSaveable { mutableStateOf(DroneSort.NEAREST) }
    var expandedSerial by rememberSaveable { mutableStateOf(focusSerial) }

    // Ticker so "seen 12 s ago" and staleness update live.
    var nowMs by remember { mutableLongStateOf(System.currentTimeMillis()) }
    LaunchedEffect(Unit) {
        while (true) {
            nowMs = System.currentTimeMillis()
            delay(1_000)
        }
    }

    val q = query.trim().lowercase(Locale.ROOT)
    val filtered = detections.filter { d ->
        q.isEmpty() ||
            d.serial.lowercase(Locale.ROOT).contains(q) ||
            d.makeLine.lowercase(Locale.ROOT).contains(q) ||
            (d.operatorId?.lowercase(Locale.ROOT)?.contains(q) == true) ||
            (d.selfIdDesc?.lowercase(Locale.ROOT)?.contains(q) == true)
    }
    val f = fix
    val shown = when (sort) {
        DroneSort.NEAREST ->
            if (f == null) filtered.sortedByDescending { it.detectedAtMs }
            else filtered.sortedBy { DroneIntel.distanceM(f.lat, f.lng, it.droneLat, it.droneLng) }
        DroneSort.NEWEST -> filtered.sortedByDescending { it.detectedAtMs }
        DroneSort.STRONGEST -> filtered.sortedByDescending { it.rssi ?: Int.MIN_VALUE }
    }

    LazyColumn(
        modifier = modifier.fillMaxSize(),
        contentPadding = androidx.compose.foundation.layout.PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        item(key = "status") {
            StatusHeader(
                running = running,
                fix = fix,
                buffered = total,
                lastUpload = lastUpload,
                onStart = { vm.startScanning() },
                onStop = { vm.stopScanning() },
                onUpload = { vm.uploadNow() },
            )
        }
        item(key = "battery") { BatteryOptimizationCard() }

        item(key = "search") {
            OutlinedTextField(
                value = query,
                onValueChange = { query = it },
                modifier = Modifier.fillMaxWidth(),
                singleLine = true,
                placeholder = { Text("Search drones — ID, make, operator") },
                leadingIcon = { Icon(Icons.Filled.Search, contentDescription = null) },
                trailingIcon = {
                    if (query.isNotEmpty()) {
                        IconButton(onClick = { query = "" }) {
                            Icon(Icons.Filled.Clear, contentDescription = "Clear search")
                        }
                    }
                },
            )
        }

        item(key = "sort") {
            Row(
                Modifier.horizontalScroll(rememberScrollState()),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                DroneSort.entries.forEach { s ->
                    FilterChip(
                        selected = sort == s,
                        onClick = { sort = s },
                        label = { Text(s.label) },
                    )
                }
            }
        }

        item(key = "count") {
          Column {
            Row(
                Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text(
                    countLine(detections, shown, q.isNotEmpty()),
                    style = MaterialTheme.typography.bodyMedium,
                    modifier = Modifier.weight(1f),
                )
                if (detections.isNotEmpty()) {
                    TextButton(onClick = { vm.clearDetections(); expandedSerial = null }) {
                        Text("Clear list")
                    }
                }
            }
            if (sort == DroneSort.NEAREST && fix == null && detections.isNotEmpty()) {
                Text(
                    "No GPS fix yet — showing newest first.",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
          }
        }

        if (detections.isEmpty()) {
            item(key = "empty") { EmptyState(running) }
        } else if (shown.isEmpty()) {
            item(key = "nomatch") {
                Text(
                    "No drones match \"${query.trim()}\".",
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier.padding(vertical = 24.dp).fillMaxWidth(),
                    textAlign = TextAlign.Center,
                )
            }
        } else {
            items(shown, key = { it.serial }) { d ->
                DroneCard(
                    d = d,
                    fix = fix,
                    nowMs = nowMs,
                    expanded = expandedSerial == d.serial,
                    onToggle = { expandedSerial = if (expandedSerial == d.serial) null else d.serial },
                    onShowOnMap = { onShowOnMap(d.serial) },
                )
            }
        }
    }
}

private fun countLine(all: List<DroneDetection>, shown: List<DroneDetection>, filtering: Boolean): String {
    fun drones(n: Int) = if (n == 1) "1 drone" else "$n drones"
    if (all.isEmpty()) return "No drones yet"
    val base = if (filtering) "${shown.size} of ${drones(all.size)}" else drones(all.size)
    val pilots = shown.count { it.hasPilot }
    return if (pilots > 0) "$base · $pilots broadcasting pilot location" else base
}

@Composable
private fun StatusHeader(
    running: Boolean,
    fix: PhoneFix?,
    buffered: Int,
    lastUpload: com.heimdall.sensor.UploadStatus?,
    onStart: () -> Unit,
    onStop: () -> Unit,
    onUpload: () -> Unit,
) {
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Box(
                    Modifier
                        .size(10.dp)
                        .clip(CircleShape)
                        .background(if (running) BrandGreen else BrandRed),
                )
                Text(
                    if (running) "  Scanning for drones" else "  Not scanning",
                    style = MaterialTheme.typography.titleMedium,
                    fontWeight = FontWeight.Bold,
                    modifier = Modifier.weight(1f),
                )
                Text(
                    fix?.let { "GPS ±%.0f m".format(it.accuracyM ?: 0f) } ?: "No GPS fix",
                    style = MaterialTheme.typography.labelMedium,
                    color = if (fix != null) BrandGreen else BrandAmber,
                )
            }
            Button(
                onClick = if (running) onStop else onStart,
                modifier = Modifier.fillMaxWidth(),
                colors = ButtonDefaults.buttonColors(containerColor = if (running) BrandRed else BrandGreen),
            ) {
                Text(
                    if (running) "Stop scanning" else "Start scanning",
                    style = MaterialTheme.typography.titleMedium,
                    modifier = Modifier.padding(vertical = 6.dp),
                )
            }
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text("$buffered buffered for upload", style = MaterialTheme.typography.bodySmall)
                    lastUpload?.let { status ->
                        val ts = SimpleDateFormat("HH:mm:ss", Locale.US).format(Date(status.timeMs))
                        Text(
                            "Last upload $ts — ${status.message}",
                            style = MaterialTheme.typography.bodySmall,
                            color = if (status.success) BrandGreen else BrandAmber,
                        )
                    }
                }
                OutlinedButton(onClick = onUpload) { Text("Upload now") }
            }
        }
    }
}

@Composable
private fun EmptyState(running: Boolean) {
    Column(
        Modifier
            .fillMaxWidth()
            .padding(vertical = 32.dp, horizontal = 8.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        if (!running) {
            Text("No drones yet", style = MaterialTheme.typography.titleMedium)
            Text(
                "Tap Start scanning to listen for Remote ID broadcasts nearby.",
                style = MaterialTheme.typography.bodyMedium,
                textAlign = TextAlign.Center,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        } else {
            Text(
                "Listening for Remote ID… drones appear here automatically",
                style = MaterialTheme.typography.titleMedium,
                textAlign = TextAlign.Center,
            )
            Text(
                "Tip: Wi-Fi Remote ID is caught much faster with Wi-Fi scan throttling turned off " +
                    "(Settings → Developer options → Wi-Fi scan throttling).",
                style = MaterialTheme.typography.bodySmall,
                textAlign = TextAlign.Center,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
    }
}

@Composable
private fun DroneCard(
    d: DroneDetection,
    fix: PhoneFix?,
    nowMs: Long,
    expanded: Boolean,
    onToggle: () -> Unit,
    onShowOnMap: () -> Unit,
) {
    val ageMs = (nowMs - d.detectedAtMs).coerceAtLeast(0)
    val stale = ageMs > STALE_AFTER_MS
    Card(
        modifier = Modifier
            .fillMaxWidth()
            .alpha(if (stale) 0.55f else 1f)
            .clickable(onClick = onToggle)
            .animateContentSize(),
        colors = if (stale) CardDefaults.cardColors() else
            CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceVariant),
    ) {
        Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(3.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(
                    d.makeLine,
                    style = MaterialTheme.typography.titleMedium,
                    fontWeight = FontWeight.Bold,
                    modifier = Modifier.weight(1f),
                )
                Icon(
                    if (expanded) Icons.Filled.ExpandLess else Icons.Filled.ExpandMore,
                    contentDescription = if (expanded) "Collapse" else "Expand",
                )
            }
            Text(
                d.serial,
                fontFamily = FontFamily.Monospace,
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            if (fix != null) {
                val dist = DroneIntel.distanceM(fix.lat, fix.lng, d.droneLat, d.droneLng)
                val dir = DroneIntel.compass(DroneIntel.bearingDeg(fix.lat, fix.lng, d.droneLat, d.droneLng))
                Text(
                    "${DroneIntel.formatDistance(dist)} $dir of you",
                    style = MaterialTheme.typography.headlineSmall,
                    fontWeight = FontWeight.Bold,
                    color = if (stale) MaterialTheme.colorScheme.onSurface else BrandRed,
                )
            }
            Text(
                if (stale) "last seen ${relativeAge(ageMs)} ago" else "seen ${relativeAge(ageMs)} ago",
                style = MaterialTheme.typography.labelMedium,
                color = if (stale) BrandAmber else BrandGreen,
            )
            val specs = buildList {
                d.heightM?.let {
                    add("~%.0f m up%s".format(it, if (d.heightAgl == true) " (AGL)" else " (above takeoff)"))
                }
                d.speedMps?.let { add("%.1f m/s".format(it)) }
                DroneIntel.headingLine(d.headingDeg, d.speedMps)?.let { add(it) }
                add("RSSI ${d.rssi?.toString() ?: "?"} dBm")
            }
            Text(specs.joinToString("  •  "), style = MaterialTheme.typography.bodySmall)

            if (expanded) {
                Spacer(Modifier.size(6.dp))
                Detail(
                    "Pilot",
                    if (d.hasPilot) {
                        val p = "%.5f, %.5f".format(d.pilotLat, d.pilotLng)
                        if (fix != null) {
                            val pd = DroneIntel.distanceM(fix.lat, fix.lng, d.pilotLat!!, d.pilotLng!!)
                            val pdir = DroneIntel.compass(
                                DroneIntel.bearingDeg(fix.lat, fix.lng, d.pilotLat, d.pilotLng),
                            )
                            "$p  (${DroneIntel.formatDistance(pd)} $pdir of you)"
                        } else p
                    } else "not broadcast",
                )
                Detail("Drone at", "%.5f, %.5f".format(d.droneLat, d.droneLng))
                Detail("Operator", d.operatorId ?: "not broadcast", mono = d.operatorId != null)
                Detail("Self-ID", d.selfIdDesc ?: "—")
                Detail("Altitude (MSL)", d.altitudeM?.let { "%.0f m".format(it) } ?: "not broadcast")
                d.speedVerticalMps?.takeIf { it != 0.0 }?.let { Detail("Climb", "%+.1f m/s".format(it)) }
                Button(
                    onClick = onShowOnMap,
                    modifier = Modifier.fillMaxWidth().padding(top = 6.dp),
                ) {
                    Icon(Icons.Filled.Map, contentDescription = null)
                    Spacer(Modifier.width(8.dp))
                    Text("Show on map")
                }
            }
        }
    }
}

@Composable
private fun Detail(label: String, value: String, mono: Boolean = false) {
    Row {
        Text(
            "$label: ",
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        Text(
            value,
            style = MaterialTheme.typography.bodySmall,
            fontFamily = if (mono) FontFamily.Monospace else FontFamily.Default,
        )
    }
}

/** "12 s" / "3 min" / "2 h". */
private fun relativeAge(ms: Long): String {
    val s = ms / 1000
    return when {
        s < 60 -> "$s s"
        s < 3600 -> "${s / 60} min"
        else -> "${s / 3600} h"
    }
}

/**
 * First-run / persistent prompt to exempt Jed 2 from battery optimization so the OS won't freeze
 * the sensing service under Doze. Fires ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, with an
 * ACTION_APPLICATION_DETAILS_SETTINGS fallback for OEMs that block the direct request.
 */
@Composable
private fun BatteryOptimizationCard() {
    val context = LocalContext.current
    val lifecycleOwner = LocalLifecycleOwner.current
    val pm = context.getSystemService(PowerManager::class.java)

    var ignoring by remember { mutableStateOf(pm?.isIgnoringBatteryOptimizations(context.packageName) ?: true) }

    // Re-check when the user returns from the system settings screen.
    DisposableEffect(lifecycleOwner) {
        val observer = LifecycleEventObserver { _, event ->
            if (event == Lifecycle.Event.ON_RESUME) {
                ignoring = pm?.isIgnoringBatteryOptimizations(context.packageName) ?: true
            }
        }
        lifecycleOwner.lifecycle.addObserver(observer)
        onDispose { lifecycleOwner.lifecycle.removeObserver(observer) }
    }

    if (ignoring) return

    Card(
        Modifier.fillMaxWidth(),
        colors = CardDefaults.cardColors(containerColor = BrandAmber.copy(alpha = 0.15f)),
    ) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text(
                "Keep sensing when locked",
                style = MaterialTheme.typography.titleSmall,
                fontWeight = FontWeight.Bold,
            )
            Text(
                "Android may freeze Jed 2 when the screen is off. Exempt it from battery " +
                    "optimization so it keeps sensing through Doze and screen-lock.",
                style = MaterialTheme.typography.bodySmall,
            )
            Button(
                onClick = { requestIgnoreBatteryOptimizations(context) },
                modifier = Modifier.fillMaxWidth(),
                colors = ButtonDefaults.buttonColors(containerColor = BrandAmber, contentColor = Color.White),
            ) { Text("Allow background sensing") }
        }
    }
}

private fun requestIgnoreBatteryOptimizations(context: android.content.Context) {
    val pkg = Uri.parse("package:${context.packageName}")
    val request = Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, pkg).apply {
        addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
    }
    val ok = runCatching { ContextCompat.startActivity(context, request, null) }.isSuccess
    if (!ok) {
        // Fallback: open the app's details page where the user can toggle it manually.
        val details = Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, pkg).apply {
            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        }
        runCatching { ContextCompat.startActivity(context, details, null) }
    }
}
