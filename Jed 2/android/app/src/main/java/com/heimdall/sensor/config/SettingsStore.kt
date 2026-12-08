package com.heimdall.sensor.config

import android.content.Context
import androidx.datastore.core.DataStore
import androidx.datastore.preferences.core.Preferences
import androidx.datastore.preferences.core.booleanPreferencesKey
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import com.heimdall.sensor.BuildConfig
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.map
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull

/** Runtime-configurable sensor settings (backend URL, ingest token, sensor identity). */
data class SensorConfig(
    val backendBaseUrl: String,
    // Jed account credentials (HTTP Basic). Replaces the old shared ingest token.
    val username: String,
    val password: String,
    val sensorId: String,
    val sensorLabel: String,
    val deviceModel: String,
    // Per-scanner enable toggles (default all on). Note: DRONE Remote ID rides on the BLE + Wi-Fi
    // radios, so enabling scanDrone keeps those radios scanning even when scanBle/scanWifi are off.
    val scanWifi: Boolean = true,
    val scanBle: Boolean = true,
    val scanCell: Boolean = true,
    val scanDrone: Boolean = true,
    // Fleet mode: allow the upload worker to drain over cellular too (default Wi-Fi-only).
    val uploadOnCellular: Boolean = false,
) {
    /** Retrofit requires a scheme and a trailing slash — see [normalizeBackendUrl]. */
    fun normalizedBaseUrl(): String = normalizeBackendUrl(backendBaseUrl)

    /** Pre-built "Basic <base64(user:pass)>" header value for uploads. */
    fun basicAuthHeader(): String {
        val raw = "$username:$password"
        val b64 = android.util.Base64.encodeToString(
            raw.toByteArray(Charsets.UTF_8), android.util.Base64.NO_WRAP,
        )
        return "Basic $b64"
    }

    val hasCredentials: Boolean get() = username.isNotBlank() && password.isNotBlank()
}

/**
 * Turn whatever the user typed into a Retrofit-ready base URL: trims, prefixes `http://` when no
 * scheme was given (people copy "192.168.1.50:8000" straight off the desktop app), and adds the
 * trailing `/` Retrofit's baseUrl() requires. Blank input falls back to the compiled-in default.
 */
fun normalizeBackendUrl(input: String): String {
    var url = input.trim()
    if (url.isEmpty()) url = BuildConfig.DEFAULT_BACKEND_BASE_URL
    if (!url.contains("://")) url = "http://$url"
    if (!url.endsWith("/")) url = "$url/"
    return url
}

/** True when [input] (after [normalizeBackendUrl]) is a valid http(s) URL Retrofit will accept. */
fun isValidBackendUrl(input: String): Boolean {
    val url = normalizeBackendUrl(input).toHttpUrlOrNull() ?: return false
    return url.host.isNotBlank()
}

private val Context.dataStore: DataStore<Preferences> by preferencesDataStore(name = "heimdall_settings")

/**
 * Thin DataStore wrapper. Defaults come from BuildConfig so a fresh install already
 * points at the emulator host (10.0.2.2) with the dev ingest token.
 */
class SettingsStore(private val context: Context) {

    private object Keys {
        val BASE_URL = stringPreferencesKey("backend_base_url")
        val USERNAME = stringPreferencesKey("username")
        val PASSWORD = stringPreferencesKey("password")
        val SENSOR_ID = stringPreferencesKey("sensor_id")
        val SENSOR_LABEL = stringPreferencesKey("sensor_label")
        val SCAN_WIFI = booleanPreferencesKey("scan_wifi")
        val SCAN_BLE = booleanPreferencesKey("scan_ble")
        val SCAN_CELL = booleanPreferencesKey("scan_cell")
        val SCAN_DRONE = booleanPreferencesKey("scan_drone")
        val UPLOAD_CELLULAR = booleanPreferencesKey("upload_cellular")
    }

    val config: Flow<SensorConfig> = context.dataStore.data.map { prefs ->
        SensorConfig(
            backendBaseUrl = prefs[Keys.BASE_URL] ?: BuildConfig.DEFAULT_BACKEND_BASE_URL,
            username = prefs[Keys.USERNAME] ?: "",
            password = prefs[Keys.PASSWORD] ?: "",
            sensorId = prefs[Keys.SENSOR_ID] ?: BuildConfig.DEFAULT_SENSOR_ID,
            sensorLabel = prefs[Keys.SENSOR_LABEL] ?: BuildConfig.DEFAULT_SENSOR_LABEL,
            deviceModel = "${android.os.Build.MANUFACTURER} ${android.os.Build.MODEL}".trim(),
            scanWifi = prefs[Keys.SCAN_WIFI] ?: true,
            scanBle = prefs[Keys.SCAN_BLE] ?: true,
            scanCell = prefs[Keys.SCAN_CELL] ?: true,
            scanDrone = prefs[Keys.SCAN_DRONE] ?: true,
            uploadOnCellular = prefs[Keys.UPLOAD_CELLULAR] ?: false,
        )
    }

    /**
     * Fleet identity: guarantee this install has a UNIQUE persisted sensor id. Fresh installs
     * (no explicit id saved) get "jed-xxxxxx" minted once, so multiple phones can share the
     * BuildConfig-default backend without their rows colliding under one sensor id. Called at
     * app start; a user-set id in Settings is never touched.
     */
    suspend fun ensureIdentity() {
        context.dataStore.edit { prefs ->
            if (prefs[Keys.SENSOR_ID].isNullOrBlank()) {
                val suffix = java.util.UUID.randomUUID().toString().replace("-", "").take(6)
                prefs[Keys.SENSOR_ID] = "jed-$suffix"
                if (prefs[Keys.SENSOR_LABEL].isNullOrBlank()) {
                    prefs[Keys.SENSOR_LABEL] = "Jed_$suffix"
                }
            }
        }
    }

    /** One-shot snapshot for non-Compose callers (Service / Worker). */
    suspend fun snapshot(): SensorConfig = config.first()

    suspend fun update(
        baseUrl: String,
        username: String,
        password: String,
        sensorId: String,
        sensorLabel: String,
    ) {
        context.dataStore.edit { prefs ->
            prefs[Keys.BASE_URL] = normalizeBackendUrl(baseUrl)
            prefs[Keys.USERNAME] = username.trim()
            prefs[Keys.PASSWORD] = password  // not trimmed: passwords may contain spaces
            prefs[Keys.SENSOR_ID] = sensorId.trim()
            prefs[Keys.SENSOR_LABEL] = sensorLabel.trim()
        }
    }

    /** Persist a per-scanner enable toggle immediately (each row switches independently). */
    suspend fun setScanWifi(enabled: Boolean) =
        context.dataStore.edit { it[Keys.SCAN_WIFI] = enabled }

    suspend fun setScanBle(enabled: Boolean) =
        context.dataStore.edit { it[Keys.SCAN_BLE] = enabled }

    suspend fun setScanCell(enabled: Boolean) =
        context.dataStore.edit { it[Keys.SCAN_CELL] = enabled }

    suspend fun setScanDrone(enabled: Boolean) =
        context.dataStore.edit { it[Keys.SCAN_DRONE] = enabled }

    suspend fun setUploadOnCellular(enabled: Boolean) =
        context.dataStore.edit { it[Keys.UPLOAD_CELLULAR] = enabled }
}
