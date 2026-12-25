package com.alphalens.app.data

import android.content.Context
import androidx.work.CoroutineWorker
import androidx.work.WorkerParameters

/**
 * 后台轮询兜底：每 15 分钟拉取服务端通知 outbox，发本地通知并 ack。
 * 生产环境应替换/补充为 FCM 或国内厂商推送；WorkManager 最小周期为 15 分钟。
 */
class AlertWorker(
    appContext: Context,
    params: WorkerParameters,
) : CoroutineWorker(appContext, params) {
    override suspend fun doWork(): Result {
        return try {
            AlphaLensApi.setBaseUrl(ServerConfig.baseUrl(applicationContext))
            AlphaLensApi.setAuthToken(ServerConfig.token(applicationContext))
            val pending = AlphaLensApi.getPendingNotifications()
            pending.forEach { item ->
                AlertNotifier.notify(applicationContext, item.id, item.title, item.text)
                AlphaLensApi.ackNotification(item.id)
            }
            Result.success()
        } catch (_: Exception) {
            Result.retry()
        }
    }
}
