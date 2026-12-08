package com.heimdall.sensor.sync

import android.content.Context
import androidx.work.BackoffPolicy
import androidx.work.Constraints
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.ExistingWorkPolicy
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import java.util.concurrent.TimeUnit

/**
 * Schedules the [UploadWorker]. Default policy is Wi-Fi-only (UNMETERED); when the user
 * enables "Upload over cellular" the constraint widens to CONNECTED. The worker re-checks
 * the same policy at runtime via [com.heimdall.sensor.net.NetworkGate.isUploadAllowed], so
 * the WorkManager constraint is a scheduling optimization, not the enforcement point.
 */
object UploadScheduler {

    private const val PERIODIC_NAME = "heimdall_periodic_upload"
    private const val ONESHOT_NAME = "heimdall_oneshot_upload"

    private fun constraints(allowCellular: Boolean) = Constraints.Builder()
        .setRequiredNetworkType(if (allowCellular) NetworkType.CONNECTED else NetworkType.UNMETERED)
        .build()

    /** Recurring drain — WorkManager's minimum period is 15 minutes. */
    fun schedulePeriodic(context: Context, allowCellular: Boolean = false) {
        val request = PeriodicWorkRequestBuilder<UploadWorker>(15, TimeUnit.MINUTES)
            .setConstraints(constraints(allowCellular))
            .setBackoffCriteria(BackoffPolicy.EXPONENTIAL, 30, TimeUnit.SECONDS)
            .build()
        WorkManager.getInstance(context).enqueueUniquePeriodicWork(
            PERIODIC_NAME,
            // UPDATE (not KEEP): the constraint must follow the cellular toggle live.
            ExistingPeriodicWorkPolicy.UPDATE,
            request,
        )
    }

    /** Fire an immediate (still network-gated) drain, e.g. after service start or a drone burst. */
    fun uploadNow(context: Context, allowCellular: Boolean = false) {
        val request = OneTimeWorkRequestBuilder<UploadWorker>()
            .setConstraints(constraints(allowCellular))
            .setBackoffCriteria(BackoffPolicy.EXPONENTIAL, 30, TimeUnit.SECONDS)
            .build()
        WorkManager.getInstance(context).enqueueUniqueWork(
            ONESHOT_NAME,
            ExistingWorkPolicy.REPLACE,
            request,
        )
    }

    fun cancelAll(context: Context) {
        WorkManager.getInstance(context).cancelUniqueWork(PERIODIC_NAME)
        WorkManager.getInstance(context).cancelUniqueWork(ONESHOT_NAME)
    }
}
