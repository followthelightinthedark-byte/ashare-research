package com.alphalens.app.data

import android.content.Context
import androidx.work.CoroutineWorker
import androidx.work.WorkerParameters

/** 每 24 小时联网检查一次公开静态模型更新；失败不阻塞。 */
class ModelUpdateWorker(appContext: Context, params: WorkerParameters) : CoroutineWorker(appContext, params) {
    override suspend fun doWork(): Result {
        ModelUpdater.checkAndUpdate(applicationContext)
        return Result.success()
    }
}
