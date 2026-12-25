package com.alphalens.app.data

import android.content.Context
import androidx.work.CoroutineWorker
import androidx.work.WorkerParameters

/**
 * 后台兜底：每 15 分钟刷新本地行情、评估本地提醒、评估到期预测并做 RLS 在线更新。
 * 单机版不连接任何自建后端。
 */
class AlertWorker(
    appContext: Context,
    params: WorkerParameters,
) : CoroutineWorker(appContext, params) {
    override suspend fun doWork(): Result {
        return try {
            LocalRepository.init(applicationContext)
            LocalRepository.refresh(applicationContext, force = true)
            AlertEngine.setAlerts(LocalRepository.getAlerts())
            AlertEngine.evaluate(applicationContext, LocalRepository.streamTick(applicationContext))
            LocalRepository.evaluatePending(applicationContext)
            Result.success()
        } catch (_: Exception) {
            Result.retry()
        }
    }
}
