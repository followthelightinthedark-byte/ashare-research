package com.alphalens.app

import android.Manifest
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import android.util.Log
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.core.app.ActivityCompat
import androidx.core.content.ContextCompat
import androidx.lifecycle.lifecycleScope
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import com.alphalens.app.data.AlphaLensApi
import com.alphalens.app.data.AlertWorker
import com.alphalens.app.data.PushRegistrar
import com.alphalens.app.data.ServerConfig
import com.alphalens.app.ui.AlphaLensApp
import com.alphalens.app.ui.theme.AlphaLensTheme
import com.google.firebase.messaging.FirebaseMessaging
import kotlinx.coroutines.launch
import kotlinx.coroutines.tasks.await
import java.util.concurrent.TimeUnit

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        AlphaLensApi.setBaseUrl(ServerConfig.baseUrl(this))
        AlphaLensApi.setAuthToken(ServerConfig.token(this))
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
        lifecycleScope.launch {
            runCatching {
                val token = FirebaseMessaging.getInstance().token.await()
                PushRegistrar.register(applicationContext, token, "fcm")
            }.onFailure {
                // 未配置 google-services.json / 设备无 Google 服务时静默降级，轮询兜底仍可用
                Log.w("AlphaLens", "FCM token unavailable: ${it.message}")
            }
        }
        setContent {
            AlphaLensTheme {
                AlphaLensApp()
            }
        }
    }
}
