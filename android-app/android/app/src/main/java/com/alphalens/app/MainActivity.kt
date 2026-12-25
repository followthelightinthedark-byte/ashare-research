package com.alphalens.app

import android.Manifest
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.core.app.ActivityCompat
import androidx.core.content.ContextCompat
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.ExistingWorkPolicy
import androidx.work.NetworkType
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.Constraints
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.WorkManager
import com.alphalens.app.data.AlertWorker
import com.alphalens.app.data.LocalRepository
import com.alphalens.app.data.ModelUpdateWorker
import com.alphalens.app.ui.AlphaLensApp
import com.alphalens.app.ui.theme.AlphaLensTheme
import java.util.concurrent.TimeUnit

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        LocalRepository.init(this)
        if (Build.VERSION.SDK_INT >= 33 &&
            ContextCompat.checkSelfPermission(this, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
        ) {
            ActivityCompat.requestPermissions(this, arrayOf(Manifest.permission.POST_NOTIFICATIONS), 1001)
        }
        WorkManager.getInstance(this).enqueueUniquePeriodicWork(
            "alphalens_alerts",
            ExistingPeriodicWorkPolicy.KEEP,
            PeriodicWorkRequestBuilder<AlertWorker>(15, TimeUnit.MINUTES).build(),
        )
        val network = Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build()
        WorkManager.getInstance(this).enqueueUniquePeriodicWork(
            "alphalens_model_update",
            ExistingPeriodicWorkPolicy.KEEP,
            PeriodicWorkRequestBuilder<ModelUpdateWorker>(24, TimeUnit.HOURS).setConstraints(network).build(),
        )
        WorkManager.getInstance(this).enqueueUniqueWork(
            "alphalens_model_update_once",
            ExistingWorkPolicy.KEEP,
            OneTimeWorkRequestBuilder<ModelUpdateWorker>().setConstraints(network).build(),
        )
        setContent {
            AlphaLensTheme {
                AlphaLensApp()
            }
        }
    }
}
