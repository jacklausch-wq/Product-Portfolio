package com.heimdall.sensor.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Card
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.heimdall.sensor.data.CameraCandidateEntity
import com.heimdall.sensor.ui.theme.BrandAmber
import com.heimdall.sensor.ui.theme.BrandGreen
import com.heimdall.sensor.ui.theme.BrandRed

/**
 * Hidden-Camera Finder results. Sortable by score or recency, filterable by network. Each row
 * expands to show EVERY contributing signal (transparency — false positives happen and the user
 * must judge). Whitelist marks a device known-good (e.g. the user's own Nest); Dismiss hides it.
 * A camera notification deep-links here with [focusId] so the offending candidate floats up.
 */
@Composable
fun CamerasScreen(vm: AppViewModel, modifier: Modifier = Modifier, focusId: String? = null) {
    val candidates by vm.cameraCandidates.collectAsStateWithLifecycle()

    var sortByScore by remember { mutableStateOf(true) }
    var networkFilter by remember { mutableStateOf<String?>(null) }
    var showDismissed by remember { mutableStateOf(false) }

    val networks = remember(candidates) {
        candidates.mapNotNull { it.networkTag }.distinct().sorted()
    }

    val visible = candidates
        .filter { showDismissed || !it.dismissed }
        .filter { networkFilter == null || it.networkTag == networkFilter }
        .sortedWith(
            compareByDescending<CameraCandidateEntity> { it.id == focusId }
                .thenComparator { a, b ->
                    if (sortByScore) b.score.compareTo(a.score) else b.lastSeen.compareTo(a.lastSeen)
                },
        )

    Column(
        modifier = modifier
            .fillMaxSize()
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Text("Hidden camera finder", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
        Text(
            "Passive scan of the network you're on for IP cameras / DVRs. Results stay on this " +
                "phone — nothing is uploaded. Scores are best-effort; tap a row to see every signal " +
                "and judge for yourself.",
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )

        // Sort + dismissed toggles.
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            FilterChip(selected = sortByScore, onClick = { sortByScore = true }, label = { Text("Score") })
            FilterChip(selected = !sortByScore, onClick = { sortByScore = false }, label = { Text("Recent") })
            FilterChip(
                selected = showDismissed,
                onClick = { showDismissed = !showDismissed },
                label = { Text("Show dismissed") },
            )
        }

        // Network filter chips.
        if (networks.isNotEmpty()) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .horizontalScroll(rememberScrollState()),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                FilterChip(
                    selected = networkFilter == null,
                    onClick = { networkFilter = null },
                    label = { Text("All networks") },
                )
                networks.forEach { net ->
                    FilterChip(
                        selected = networkFilter == net,
                        onClick = { networkFilter = net },
                        label = { Text(net.take(24)) },
                    )
                }
            }
        }

        if (visible.isEmpty()) {
            Text(
                "No camera candidates yet. Join a Wi-Fi network with sensing on — Jed sweeps the " +
                    "subnet automatically and lists anything camera-like it finds.",
                style = MaterialTheme.typography.bodyMedium,
            )
            return@Column
        }

        LazyColumn(verticalArrangement = Arrangement.spacedBy(10.dp)) {
            items(visible, key = { it.id }) { c ->
                CameraRow(
                    c = c,
                    focused = c.id == focusId,
                    onWhitelist = { vm.whitelistCamera(c.id) },
                    onUnwhitelist = { vm.unwhitelistCamera(c.id) },
                    onDismiss = { vm.dismissCamera(c.id) },
                    onRestore = { vm.restoreCamera(c.id) },
                )
            }
        }
    }
}

@Composable
private fun CameraRow(
    c: CameraCandidateEntity,
    focused: Boolean,
    onWhitelist: () -> Unit,
    onUnwhitelist: () -> Unit,
    onDismiss: () -> Unit,
    onRestore: () -> Unit,
) {
    var expanded by remember { mutableStateOf(focused) }
    val tierColor = when {
        c.score >= 80 -> BrandRed
        c.score >= 50 -> BrandAmber
        else -> BrandGreen
    }
    val cardModifier = if (focused) {
        Modifier.fillMaxWidth().border(2.dp, BrandRed, RoundedCornerShape(12.dp))
    } else {
        Modifier.fillMaxWidth()
    }

    Card(cardModifier) {
        Column(
            Modifier
                .fillMaxWidth()
                .clickable { expanded = !expanded }
                .padding(12.dp),
            verticalArrangement = Arrangement.spacedBy(4.dp),
        ) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(
                    c.label ?: c.id,
                    style = MaterialTheme.typography.titleSmall,
                    fontWeight = FontWeight.Bold,
                    modifier = Modifier.weight(1f),
                )
                Pill("${c.kind} • ${c.score}", tierColor)
            }
            Text(
                "${c.id}  •  ${c.networkTag ?: "unknown network"}",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            if (c.whitelisted) Pill("WHITELISTED (known-good)", BrandGreen)
            if (c.dismissed) Pill("DISMISSED", Color.Gray)

            if (expanded) {
                Text(
                    "Signals that contributed:",
                    style = MaterialTheme.typography.labelMedium,
                    fontWeight = FontWeight.Bold,
                    modifier = Modifier.padding(top = 4.dp),
                )
                c.matchedSignals.split("  |  ").forEach { sig ->
                    Text("• $sig", style = MaterialTheme.typography.bodySmall)
                }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
                    if (c.whitelisted) {
                        OutlinedButton(onClick = onUnwhitelist, modifier = Modifier.weight(1f)) { Text("Un-whitelist") }
                    } else {
                        OutlinedButton(onClick = onWhitelist, modifier = Modifier.weight(1f)) { Text("Whitelist") }
                    }
                    if (c.dismissed) {
                        TextButton(onClick = onRestore, modifier = Modifier.weight(1f)) { Text("Restore") }
                    } else {
                        TextButton(onClick = onDismiss, modifier = Modifier.weight(1f)) { Text("Dismiss") }
                    }
                }
            } else {
                Text(
                    c.matchedSignals.substringBefore("  |  "),
                    style = MaterialTheme.typography.bodySmall,
                    maxLines = 1,
                )
            }
        }
    }
}

@Composable
private fun Pill(label: String, color: Color) {
    Text(
        label,
        style = MaterialTheme.typography.labelSmall,
        fontWeight = FontWeight.Bold,
        color = Color.White,
        modifier = Modifier
            .clip(RoundedCornerShape(6.dp))
            .background(color)
            .padding(horizontal = 8.dp, vertical = 2.dp),
    )
}
