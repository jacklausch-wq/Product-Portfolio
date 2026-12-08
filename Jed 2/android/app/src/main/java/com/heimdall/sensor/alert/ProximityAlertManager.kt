package com.heimdall.sensor.alert

import android.Manifest
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.media.AudioAttributes
import android.media.RingtoneManager
import android.os.Build
import android.os.CombinedVibration
import android.os.VibrationEffect
import android.os.Vibrator
import android.os.VibratorManager
import androidx.core.app.ActivityCompat
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import com.heimdall.sensor.R
import com.heimdall.sensor.SensorState
import com.heimdall.sensor.intel.FollowerAlert
import com.heimdall.sensor.opendroneid.DroneDetection
import com.heimdall.sensor.opendroneid.DroneIntel

/**
 * Owns the two notification channels and the drone proximity alert (haptics + audio + banner).
 * Also builds the persistent foreground-service notification.
 */
class ProximityAlertManager(private val context: Context) {

    private val notifier = NotificationManagerCompat.from(context)

    private val vibrator: Vibrator? by lazy {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            (context.getSystemService(Context.VIBRATOR_MANAGER_SERVICE) as? VibratorManager)?.defaultVibrator
        } else {
            @Suppress("DEPRECATION")
            context.getSystemService(Context.VIBRATOR_SERVICE) as? Vibrator
        }
    }

    fun ensureChannels() {
        val manager = context.getSystemService(NotificationManager::class.java)

        val scan = NotificationChannel(
            CHANNEL_SCAN,
            context.getString(R.string.scan_channel_name),
            NotificationManager.IMPORTANCE_LOW,
        ).apply {
            description = context.getString(R.string.scan_channel_desc)
            setShowBadge(false)
        }

        val alertSound = RingtoneManager.getDefaultUri(RingtoneManager.TYPE_ALARM)
            ?: RingtoneManager.getDefaultUri(RingtoneManager.TYPE_NOTIFICATION)
        val alert = NotificationChannel(
            CHANNEL_ALERT,
            context.getString(R.string.alert_channel_name),
            NotificationManager.IMPORTANCE_HIGH,
        ).apply {
            description = context.getString(R.string.alert_channel_desc)
            enableVibration(true)
            vibrationPattern = ALERT_VIBRATION
            enableLights(true)
            setBypassDnd(true)
            setSound(
                alertSound,
                AudioAttributes.Builder()
                    .setUsage(AudioAttributes.USAGE_ALARM)
                    .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION)
                    .build(),
            )
        }
        val follower = NotificationChannel(
            CHANNEL_FOLLOWER,
            context.getString(R.string.follower_channel_name),
            NotificationManager.IMPORTANCE_HIGH,
        ).apply {
            description = context.getString(R.string.follower_channel_desc)
            enableVibration(true)
            vibrationPattern = ALERT_VIBRATION
            enableLights(true)
        }
        val camera = NotificationChannel(
            CHANNEL_CAMERA,
            context.getString(R.string.camera_channel_name),
            NotificationManager.IMPORTANCE_HIGH,
        ).apply {
            description = context.getString(R.string.camera_channel_desc)
            enableVibration(true)
            vibrationPattern = ALERT_VIBRATION
            enableLights(true)
        }

        manager.createNotificationChannel(scan)
        manager.createNotificationChannel(alert)
        manager.createNotificationChannel(follower)
        manager.createNotificationChannel(camera)
    }

    /** The mandatory persistent notification for the foreground scanning service. */
    fun buildForegroundNotification(contentText: String): Notification =
        NotificationCompat.Builder(context, CHANNEL_SCAN)
            .setContentTitle(context.getString(R.string.scan_notification_title))
            .setContentText(contentText)
            .setSmallIcon(R.drawable.ic_scan)
            .setOngoing(true)
            .setContentIntent(openAppIntent(target = null))
            .setForegroundServiceBehavior(NotificationCompat.FOREGROUND_SERVICE_IMMEDIATE)
            .setPriority(NotificationCompat.PRIORITY_LOW)
            .build()

    /**
     * Per-serial last-sighting times. The loud alert fires only on the FIRST detection of an
     * appearance — a serial that has been quiet for [NEW_SESSION_MS] counts as newly arrived
     * again. Burst-mode tracking then stays silent while the same drone streams detections.
     */
    private val lastSeenAtMs = java.util.concurrent.ConcurrentHashMap<String, Long>()

    /** Timestamps of recent loud alerts (any serial), for the global rate cap. */
    private val alertTimes = ArrayDeque<Long>()

    /** Evict serials unseen for well past a session so a serial-rotating spoofer can't grow the map. */
    private fun pruneSeen(nowMs: Long) {
        if (lastSeenAtMs.size < 512) return
        lastSeenAtMs.entries.removeIf { nowMs - it.value > 2 * NEW_SESSION_MS }
    }

    /** Fire the high-priority proximity alert: haptics + audio + map-linked banner. */
    fun raiseDroneAlert(detection: DroneDetection) {
        SensorState.onDroneDetected(detection)

        val nowMs = System.currentTimeMillis()
        pruneSeen(nowMs)
        val prev = lastSeenAtMs.put(detection.serial, nowMs)
        val isNewAppearance = prev == null || nowMs - prev > NEW_SESSION_MS
        if (!isNewAppearance) return

        // Global blast cap: a spoofer rotating serials can't drive endless alarms/haptics —
        // at most MAX_ALERTS_PER_WINDOW loud alerts fire in any ALERT_RATE_WINDOW_MS.
        synchronized(alertTimes) {
            alertTimes.removeAll { nowMs - it > ALERT_RATE_WINDOW_MS }
            if (alertTimes.size >= MAX_ALERTS_PER_WINDOW) return
            alertTimes.add(nowMs)
        }

        // Continuous haptic burst (independent of the channel vibration so it fires even
        // if the alert notification is coalesced).
        triggerHaptics()

        // "320 m NE of you" — computed from the phone's live fix to the drone's broadcast position.
        val fix = SensorState.phoneFix.value
        val whereLine = if (fix != null) {
            val dist = DroneIntel.distanceM(fix.lat, fix.lng, detection.droneLat, detection.droneLng)
            val dir = DroneIntel.compass(
                DroneIntel.bearingDeg(fix.lat, fix.lng, detection.droneLat, detection.droneLng),
            )
            "${DroneIntel.formatDistance(dist)} $dir of you"
        } else {
            "position ${"%.5f, %.5f".format(detection.droneLat, detection.droneLng)}"
        }

        val pilotLine = if (detection.hasPilot) {
            "Pilot: %.5f, %.5f".format(detection.pilotLat, detection.pilotLng)
        } else {
            "Pilot: not broadcast"
        }
        val body = buildString {
            append(whereLine).append('\n')
            append(detection.makeLine).append("  •  ").append(detection.serial).append('\n')
            detection.heightM?.let { append("Height: ~%.0f m up".format(it)) }
                ?: detection.altitudeM?.let { append("Alt (MSL): %.0f m".format(it)) }
            DroneIntel.headingLine(detection.headingDeg, detection.speedMps)?.let {
                append("  •  ").append(it)
            }
            append('\n').append(pilotLine)
            detection.operatorId?.let { append('\n').append("Operator reg: ").append(it) }
        }

        // Lock-screen safe: the public version shows only a generic line; the full body
        // (coordinates, operator reg) appears only once the device is unlocked.
        val publicNotification = NotificationCompat.Builder(context, CHANNEL_ALERT)
            .setContentTitle(context.getString(R.string.alert_notification_title))
            .setContentText(whereLine)
            .setSmallIcon(R.drawable.ic_drone_alert)
            .setPriority(NotificationCompat.PRIORITY_MAX)
            .setCategory(NotificationCompat.CATEGORY_ALARM)
            .build()

        val notification = NotificationCompat.Builder(context, CHANNEL_ALERT)
            .setContentTitle(context.getString(R.string.alert_notification_title))
            .setContentText(whereLine)
            .setStyle(NotificationCompat.BigTextStyle().bigText(body))
            .setSmallIcon(R.drawable.ic_drone_alert)
            .setPriority(NotificationCompat.PRIORITY_MAX)
            .setCategory(NotificationCompat.CATEGORY_ALARM)
            .setVibrate(ALERT_VIBRATION)
            .setVisibility(NotificationCompat.VISIBILITY_PRIVATE)
            .setPublicVersion(publicNotification)
            .setAutoCancel(true)
            .setContentIntent(openAppIntent(target = NAV_DRONES, focusSerial = detection.serial))
            .build()

        if (hasNotificationPermission()) {
            // Unique id per serial so multiple simultaneous drones each get a banner.
            notifier.notify(ALERT_NOTIFICATION_BASE_ID + (detection.serial.hashCode() and 0xFFFF), notification)
        }
    }

    /**
     * High-priority "possible follower" alert. Tapping it opens the Devices screen focused on
     * the offending device.
     */
    fun raiseFollowerAlert(alert: FollowerAlert) {
        triggerHaptics()
        val title = if (alert.flagged) {
            "${context.getString(R.string.follower_notification_title)} (flagged)"
        } else {
            context.getString(R.string.follower_notification_title)
        }
        val text = "${alert.plainName} — seen ${alert.timesSeen} times over ${alert.minutes} min as you moved."

        val notification = NotificationCompat.Builder(context, CHANNEL_FOLLOWER)
            .setContentTitle(title)
            .setContentText(text)
            .setStyle(NotificationCompat.BigTextStyle().bigText(text))
            .setSmallIcon(R.drawable.ic_drone_alert)
            .setPriority(NotificationCompat.PRIORITY_HIGH)
            .setCategory(NotificationCompat.CATEGORY_MESSAGE)
            .setVibrate(ALERT_VIBRATION)
            .setAutoCancel(true)
            .setContentIntent(openAppIntent(target = NAV_DEVICES, focusMac = alert.mac))
            .build()

        if (hasNotificationPermission()) {
            notifier.notify(FOLLOWER_NOTIFICATION_BASE_ID + (alert.mac.hashCode() and 0xFFFF), notification)
        }
    }

    /**
     * Higher-priority Hidden-Camera Finder alert. Fired for a new "likely" (>=50) / "confirmed"
     * (>=80) hit or a known camera device seen on a new network/location. Tapping deep-links into
     * the Cameras screen focused on the offending candidate. Camera results stay on-device.
     */
    fun raiseCameraAlert(
        id: String,
        score: Int,
        tier: String,
        label: String?,
        matchedSignals: String,
        networkTag: String?,
    ) {
        triggerHaptics()
        val title = "Possible hidden camera (${tier}, score $score)"
        val headline = label?.let { "$it — $id" } ?: id
        val body = buildString {
            append(headline).append('\n')
            networkTag?.let { append("Network/location: $it").append('\n') }
            append(matchedSignals)
        }
        val notification = NotificationCompat.Builder(context, CHANNEL_CAMERA)
            .setContentTitle(title)
            .setContentText(headline)
            .setStyle(NotificationCompat.BigTextStyle().bigText(body))
            .setSmallIcon(R.drawable.ic_drone_alert)
            .setPriority(NotificationCompat.PRIORITY_HIGH)
            .setCategory(NotificationCompat.CATEGORY_MESSAGE)
            .setVibrate(ALERT_VIBRATION)
            .setAutoCancel(true)
            .setContentIntent(openAppIntent(target = NAV_CAMERAS, candidateId = id))
            .build()

        if (hasNotificationPermission()) {
            notifier.notify(CAMERA_NOTIFICATION_BASE_ID + (id.hashCode() and 0xFFFF), notification)
        }
    }

    private fun triggerHaptics() {
        val v = vibrator ?: return
        if (!v.hasVibrator()) return
        // Repeating waveform (index 0) = continuous buzz; cancelled by [stopHaptics] shortly after.
        val effect = VibrationEffect.createWaveform(HAPTIC_WAVEFORM, /* repeat = */ 0)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            val vm = context.getSystemService(Context.VIBRATOR_MANAGER_SERVICE) as? VibratorManager
            vm?.vibrate(CombinedVibration.createParallel(effect))
        } else {
            @Suppress("DEPRECATION")
            v.vibrate(effect)
        }
        // Auto-stop the repeating buzz after the alert window.
        android.os.Handler(context.mainLooper).postDelayed({ stopHaptics() }, HAPTIC_DURATION_MS)
    }

    fun stopHaptics() {
        vibrator?.cancel()
    }

    private fun openAppIntent(
        target: String?,
        focusMac: String? = null,
        candidateId: String? = null,
        focusSerial: String? = null,
    ): PendingIntent {
        val intent = Intent().apply {
            setClassName(context, "com.heimdall.sensor.ui.MainActivity")
            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP)
            if (target != null) putExtra(EXTRA_NAVIGATE, target)
            if (focusMac != null) putExtra(EXTRA_FOCUS_MAC, focusMac)
            if (candidateId != null) putExtra(EXTRA_CANDIDATE_ID, candidateId)
            if (focusSerial != null) putExtra(EXTRA_FOCUS_SERIAL, focusSerial)
        }
        val requestCode =
            (target?.hashCode() ?: 0) xor (focusMac?.hashCode() ?: 0) xor (candidateId?.hashCode() ?: 0) xor
                (focusSerial?.hashCode() ?: 0)
        return PendingIntent.getActivity(
            context, requestCode, intent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
    }

    private fun hasNotificationPermission(): Boolean =
        Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU ||
            ActivityCompat.checkSelfPermission(
                context, Manifest.permission.POST_NOTIFICATIONS,
            ) == PackageManager.PERMISSION_GRANTED

    companion object {
        const val CHANNEL_SCAN = "heimdall_scan"

        /** Quiet time after which the same serial counts as a NEW appearance and re-alerts. */
        const val NEW_SESSION_MS = 5 * 60_000L

        /** Global cap on loud alerts, so spoofed serials can't drive endless alarms/haptics. */
        const val MAX_ALERTS_PER_WINDOW = 6
        const val ALERT_RATE_WINDOW_MS = 60_000L
        const val CHANNEL_ALERT = "heimdall_drone_alert"
        const val CHANNEL_FOLLOWER = "heimdall_follower_alert"
        const val CHANNEL_CAMERA = "heimdall_camera_alert"
        const val FOREGROUND_NOTIFICATION_ID = 1001
        const val ALERT_NOTIFICATION_BASE_ID = 2000
        const val FOLLOWER_NOTIFICATION_BASE_ID = 3000
        const val CAMERA_NOTIFICATION_BASE_ID = 4000
        const val EXTRA_NAVIGATE = "navigate_to"
        const val EXTRA_FOCUS_MAC = "focus_mac"
        const val EXTRA_CANDIDATE_ID = "candidate_id"
        /** Hashed drone serial to expand on the Drones tab (drone alerts). */
        const val EXTRA_FOCUS_SERIAL = "focus_serial"
        const val NAV_DRONES = "drones"
        const val NAV_MAP = "map"
        const val NAV_DEVICES = "devices"
        const val NAV_CAMERAS = "cameras"

        private val ALERT_VIBRATION = longArrayOf(0, 600, 250, 600, 250, 600)
        private val HAPTIC_WAVEFORM = longArrayOf(0, 500, 200)  // on/off, repeated
        private const val HAPTIC_DURATION_MS = 5_000L
    }
}
