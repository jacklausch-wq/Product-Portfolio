package com.heimdall.sensor

import android.app.Application
import android.content.Context
import android.util.Log
import androidx.work.Configuration
import com.heimdall.sensor.config.SettingsStore
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch
import org.osmdroid.config.Configuration as OsmConfig

/**
 * Application entry point.
 *  - Provides the on-demand WorkManager configuration (the default initializer is disabled
 *    in the manifest so we control setup).
 *  - Initializes osmdroid's tile cache / user agent before any MapView is created.
 */
class HeimdallApp : Application(), Configuration.Provider {

    override fun onCreate() {
        super.onCreate()
        // osmdroid requires a user agent (some tile servers reject blank UAs) and a writable cache.
        val osmPrefs = getSharedPreferences("osmdroid", Context.MODE_PRIVATE)
        OsmConfig.getInstance().apply {
            load(this@HeimdallApp, osmPrefs)
            userAgentValue = packageName
        }
        // Fleet identity: mint a unique per-install sensor id ("jed-xxxxxx") on first launch,
        // before any scan/upload can run, so multiple phones never collide on one id.
        CoroutineScope(SupervisorJob() + Dispatchers.IO).launch {
            SettingsStore(this@HeimdallApp).ensureIdentity()
        }
    }

    override val workManagerConfiguration: Configuration
        get() = Configuration.Builder()
            .setMinimumLoggingLevel(Log.INFO)
            .build()
}
