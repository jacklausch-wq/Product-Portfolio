package com.heimdall.sensor.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Card
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.heimdall.sensor.intel.DeviceMark
import com.heimdall.sensor.intel.DeviceSummary
import com.heimdall.sensor.intel.proximityWord
import com.heimdall.sensor.ui.theme.BrandAmber
import com.heimdall.sensor.ui.theme.BrandGreen
import com.heimdall.sensor.ui.theme.BrandRed

/**
 * Lists recently-seen BLE devices in plain speak with Mine / Flag / Clear controls. A follower
 * notification deep-links here with [focusMac] so the offending device floats to the top and is
 * outlined.
 */
@Composable
fun DevicesScreen(vm: AppViewModel, modifier: Modifier = Modifier, focusMac: String? = null) {
    val devices by vm.deviceSummaries.collectAsStateWithLifecycle()

    // Focused device first (if still present), then most-recently-seen.
    val ordered = devices.sortedWith(
        compareByDescending<DeviceSummary> { it.mac == focusMac }.thenByDescending { it.lastSeenMs },
    )

    Column(
        modifier = modifier
            .fillMaxSize()
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Text("Nearby devices", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
        Text(
            "${devices.size} device(s) tracked. Mark yours as MINE to silence them; FLAG a device " +
                "to be alerted sooner if it follows you.",
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )

        if (ordered.isEmpty()) {
            Text(
                "No devices yet. Start sensing and move around — Jed will list what it hears.",
                style = MaterialTheme.typography.bodyMedium,
            )
            return@Column
        }

        LazyColumn(verticalArrangement = Arrangement.spacedBy(10.dp)) {
            items(ordered, key = { it.mac }) { d ->
                DeviceRow(
                    d = d,
                    focused = d.mac == focusMac,
                    onMine = { vm.markMine(d.mac) },
                    onFlag = { vm.markFlagged(d.mac) },
                    onClear = { vm.clearMark(d.mac) },
                )
            }
        }
    }
}

@Composable
private fun DeviceRow(
    d: DeviceSummary,
    focused: Boolean,
    onMine: () -> Unit,
    onFlag: () -> Unit,
    onClear: () -> Unit,
) {
    val nowMs = System.currentTimeMillis()
    val minutes = ((nowMs - d.firstSeenMs) / 60_000L).coerceAtLeast(0)
    val cardModifier = if (focused) {
        Modifier
            .fillMaxWidth()
            .border(2.dp, BrandRed, RoundedCornerShape(12.dp))
    } else {
        Modifier.fillMaxWidth()
    }

    Card(cardModifier) {
        Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(
                    d.plainName,
                    style = MaterialTheme.typography.titleSmall,
                    fontWeight = FontWeight.Bold,
                    modifier = Modifier.weight(1f),
                )
                MarkBadge(d.mark)
            }
            Text(
                "${d.mac}  •  RSSI ${d.lastRssi ?: "?"} dBm  •  ${proximityWord(d.lastRssi)}",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            Text(
                "Seen ${d.timesSeen}× over $minutes min  •  ${d.distinctLocations} location(s)  •  " +
                    "${d.distinctTimeBuckets} time window(s)",
                style = MaterialTheme.typography.bodySmall,
            )
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
                OutlinedButton(onClick = onMine, modifier = Modifier.weight(1f)) { Text("Mine") }
                OutlinedButton(onClick = onFlag, modifier = Modifier.weight(1f)) { Text("Flag") }
                TextButton(onClick = onClear, modifier = Modifier.weight(1f)) { Text("Clear") }
            }
        }
    }
}

@Composable
private fun MarkBadge(mark: DeviceMark) {
    if (mark == DeviceMark.NONE) return
    val (label, color) = when (mark) {
        DeviceMark.MINE -> "MINE" to BrandGreen
        DeviceMark.FLAGGED -> "FLAGGED" to BrandAmber
        DeviceMark.NONE -> return
    }
    Text(
        label,
        style = MaterialTheme.typography.labelSmall,
        fontWeight = FontWeight.Bold,
        color = androidx.compose.ui.graphics.Color.White,
        modifier = Modifier
            .clip(RoundedCornerShape(6.dp))
            .background(color)
            .padding(horizontal = 8.dp, vertical = 2.dp),
    )
}
