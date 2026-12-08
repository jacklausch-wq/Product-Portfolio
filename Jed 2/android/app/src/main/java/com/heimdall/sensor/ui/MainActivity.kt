package com.heimdall.sensor.ui

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Devices
import androidx.compose.material.icons.filled.Radar
import androidx.compose.material.icons.filled.Map
import androidx.compose.material.icons.filled.Security
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material.icons.filled.Videocam
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.lifecycle.viewmodel.compose.viewModel
import com.heimdall.sensor.alert.ProximityAlertManager
import com.heimdall.sensor.ui.theme.HeimdallTheme

class MainActivity : ComponentActivity() {

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val nav = intent?.getStringExtra(ProximityAlertManager.EXTRA_NAVIGATE)
        val focusMac = intent?.getStringExtra(ProximityAlertManager.EXTRA_FOCUS_MAC)
        val focusCandidateId = intent?.getStringExtra(ProximityAlertManager.EXTRA_CANDIDATE_ID)
        val focusSerial = intent?.getStringExtra(ProximityAlertManager.EXTRA_FOCUS_SERIAL)
        val startTab = when (nav) {
            ProximityAlertManager.NAV_DRONES -> Tab.DRONES
            ProximityAlertManager.NAV_MAP -> Tab.MAP
            ProximityAlertManager.NAV_DEVICES -> Tab.DEVICES
            ProximityAlertManager.NAV_CAMERAS -> Tab.CAMERAS
            else -> Tab.DRONES
        }
        setContent {
            HeimdallTheme {
                RootScreen(
                    startTab = startTab,
                    focusMac = focusMac,
                    focusCandidateId = focusCandidateId,
                    focusSerial = focusSerial,
                )
            }
        }
    }
}

/** Bottom-nav order: drone search first, then its map, then the secondary tools. */
private enum class Tab(val label: String, val icon: ImageVector) {
    DRONES("Drones", Icons.Filled.Radar),
    MAP("Map", Icons.Filled.Map),
    DEVICES("Devices", Icons.Filled.Devices),
    CAMERAS("Cameras", Icons.Filled.Videocam),
    SETTINGS("Settings", Icons.Filled.Settings),
}

@Composable
private fun RootScreen(
    startTab: Tab,
    focusMac: String?,
    focusCandidateId: String? = null,
    focusSerial: String? = null,
    vm: AppViewModel = viewModel(),
) {
    val context = LocalContext.current
    var granted by remember { mutableStateOf(Permissions.allGranted(context)) }
    var selected by rememberSaveable { mutableStateOf(startTab) }
    // Drone to expand on the Drones tab (from a drone alert deep-link).
    var listFocusSerial by rememberSaveable { mutableStateOf(focusSerial) }
    // Drone to center the map on (from "Show on map" or a NAV_MAP deep-link). Consumed once.
    var mapFocusSerial by rememberSaveable {
        mutableStateOf(if (startTab == Tab.MAP) focusSerial else null)
    }

    val launcher = androidx.activity.compose.rememberLauncherForActivityResult(
        ActivityResultContracts.RequestMultiplePermissions(),
    ) { granted = Permissions.allGranted(context) }

    if (!granted) {
        PermissionGate(onRequest = { launcher.launch(Permissions.required) })
        return
    }

    Scaffold(
        bottomBar = {
            NavigationBar {
                Tab.entries.forEach { tab ->
                    NavigationBarItem(
                        selected = selected == tab,
                        onClick = { selected = tab },
                        icon = { Icon(tab.icon, contentDescription = tab.label) },
                        label = { Text(tab.label) },
                    )
                }
            }
        },
    ) { padding ->
        when (selected) {
            Tab.DRONES -> DronesScreen(
                vm,
                Modifier.padding(padding),
                focusSerial = listFocusSerial,
                onShowOnMap = { serial ->
                    listFocusSerial = serial
                    mapFocusSerial = serial
                    selected = Tab.MAP
                },
            )
            Tab.MAP -> MapScreen(
                vm,
                Modifier.padding(padding),
                focusSerial = mapFocusSerial,
                onFocusConsumed = { mapFocusSerial = null },
            )
            Tab.DEVICES -> DevicesScreen(vm, Modifier.padding(padding), focusMac = focusMac)
            Tab.CAMERAS -> CamerasScreen(vm, Modifier.padding(padding), focusId = focusCandidateId)
            Tab.SETTINGS -> SettingsScreen(vm, Modifier.padding(padding))
        }
    }
}

@Composable
private fun PermissionGate(onRequest: () -> Unit) {
    val scroll = rememberScrollState()
    Column(
        modifier = Modifier
            .fillMaxSize()
            .verticalScroll(scroll)
            .padding(24.dp),
        verticalArrangement = Arrangement.spacedBy(16.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Icon(
            Icons.Filled.Security,
            contentDescription = null,
            modifier = Modifier.padding(top = 32.dp),
            tint = MaterialTheme.colorScheme.primary,
        )
        Text(
            "Jed 2 needs permission to sense",
            style = MaterialTheme.typography.headlineSmall,
            textAlign = TextAlign.Center,
        )
        Text(
            "Passive RF collection requires access to location, Bluetooth, Wi-Fi and cellular " +
                "radios, plus notifications for drone alerts. Nothing is uploaded except over Wi-Fi.",
            style = MaterialTheme.typography.bodyMedium,
            textAlign = TextAlign.Center,
        )
        Permissions.rationale.forEach { (perm, why) ->
            Card(modifier = Modifier.fillMaxWidth()) {
                Column(Modifier.padding(12.dp)) {
                    Text(
                        perm.substringAfterLast('.'),
                        style = MaterialTheme.typography.labelLarge,
                        color = MaterialTheme.colorScheme.primary,
                    )
                    Text(why, style = MaterialTheme.typography.bodySmall)
                }
            }
        }
        Button(onClick = onRequest, modifier = Modifier.fillMaxWidth()) {
            Text("Grant permissions")
        }
    }
}
