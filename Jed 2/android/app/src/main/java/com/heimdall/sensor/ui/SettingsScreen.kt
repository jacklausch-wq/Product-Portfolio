package com.heimdall.sensor.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.heimdall.sensor.config.isValidBackendUrl
import com.heimdall.sensor.config.normalizeBackendUrl

/** Runtime configuration of the backend endpoint, ingest token and sensor identity. */
@Composable
fun SettingsScreen(vm: AppViewModel, modifier: Modifier = Modifier) {
    val config by vm.config.collectAsStateWithLifecycle()

    var baseUrl by remember { mutableStateOf("") }
    var username by remember { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var sensorId by remember { mutableStateOf("") }
    var sensorLabel by remember { mutableStateOf("") }
    var seeded by remember { mutableStateOf(false) }
    var saved by remember { mutableStateOf(false) }

    // Seed the fields once, when the persisted config first loads.
    LaunchedEffect(config) {
        val c = config
        if (c != null && !seeded) {
            baseUrl = c.backendBaseUrl
            username = c.username
            password = c.password
            sensorId = c.sensorId
            sensorLabel = c.sensorLabel
            seeded = true
        }
    }

    Column(
        modifier = modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Text("Scanning", style = MaterialTheme.typography.titleMedium)
        Text(
            "Jed collects drone Remote ID only. The Wi-Fi and Bluetooth radios scan solely to " +
                "catch drone broadcasts — no other device signals are stored or uploaded.",
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        ScannerToggleRow("Drone (Remote ID)", config?.scanDrone ?: true) { vm.setScanDrone(it) }

        Text("Your Jed account", style = MaterialTheme.typography.titleMedium)
        Text(
            "Sign in with the username and password you were given. Uploads are attributed to " +
                "your account, and each drone you catch is labelled as seen by you.",
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )

        val urlValid = baseUrl.isBlank() || isValidBackendUrl(baseUrl)
        OutlinedTextField(
            value = baseUrl,
            onValueChange = { baseUrl = it; saved = false },
            label = { Text("Backend base URL") },
            supportingText = {
                Text(
                    if (urlValid) {
                        "Enter the phone upload address shown in the bottom-right corner of the " +
                            "Jed desktop app (e.g. http://192.168.1.50:8000)"
                    } else {
                        "That doesn't look like an address — try e.g. http://192.168.1.50:8000"
                    },
                )
            },
            isError = !urlValid,
            singleLine = true,
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri),
            modifier = Modifier.fillMaxWidth(),
        )
        OutlinedTextField(
            value = username,
            onValueChange = { username = it; saved = false },
            label = { Text("Username") },
            singleLine = true,
            modifier = Modifier.fillMaxWidth(),
        )
        OutlinedTextField(
            value = password,
            onValueChange = { password = it; saved = false },
            label = { Text("Password") },
            visualTransformation = PasswordVisualTransformation(),
            singleLine = true,
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password),
            modifier = Modifier.fillMaxWidth(),
        )
        OutlinedTextField(
            value = sensorId,
            onValueChange = { sensorId = it; saved = false },
            label = { Text("Sensor ID") },
            supportingText = { Text("Auto-assigned per phone; rename if you like") },
            singleLine = true,
            modifier = Modifier.fillMaxWidth(),
        )
        OutlinedTextField(
            value = sensorLabel,
            onValueChange = { sensorLabel = it; saved = false },
            label = { Text("Sensor label") },
            supportingText = { Text("Human name, e.g. Phone_Sensor_Alpha") },
            singleLine = true,
            modifier = Modifier.fillMaxWidth(),
        )

        Button(
            onClick = {
                // Accept "192.168.1.50:8000" — prefix http:// and add Retrofit's trailing slash.
                baseUrl = normalizeBackendUrl(baseUrl)
                vm.saveSettings(baseUrl, username, password, sensorId, sensorLabel)
                saved = true
            },
            enabled = urlValid,
            modifier = Modifier.fillMaxWidth(),
        ) { Text(if (saved) "Saved" else "Save settings") }

        config?.let {
            Text(
                "Device model reported to backend: ${it.deviceModel}",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }

        Text("Uploads", style = MaterialTheme.typography.titleMedium)
        ScannerToggleRow(
            "Upload over cellular",
            config?.uploadOnCellular ?: false,
        ) { vm.setUploadOnCellular(it) }
        Text(
            if (config?.uploadOnCellular == true) {
                "Uploads use any internet connection (Wi-Fi or cellular), so detections reach " +
                    "the backend even away from home. Watch mobile-data usage on busy days."
            } else {
                "Uploads are Wi-Fi only. On cellular the buffer accumulates locally and drains " +
                    "on the next Wi-Fi connection."
            } + " Drone detections are kept on the device forever.",
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
    }
}

/** A single label + Switch row; the change is persisted immediately by the caller. */
@Composable
private fun ScannerToggleRow(label: String, checked: Boolean, onCheckedChange: (Boolean) -> Unit) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.SpaceBetween,
    ) {
        Text(label, style = MaterialTheme.typography.bodyLarge)
        Switch(checked = checked, onCheckedChange = onCheckedChange)
    }
}
