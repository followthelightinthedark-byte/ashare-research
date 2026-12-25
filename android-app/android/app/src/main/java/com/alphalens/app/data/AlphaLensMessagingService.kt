package com.alphalens.app.data

import com.google.firebase.messaging.FirebaseMessagingService
import com.google.firebase.messaging.RemoteMessage
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch

/**
 * FCM 入口（可选）：需要在 Android Studio 配置 google-services.json 与 google-services 插件；
 * 国内设备可改为华为/小米/OPPO/vivo/个推 SDK，并复用 PushRegistrar/AlertNotifier。
 */
class AlphaLensMessagingService : FirebaseMessagingService() {
    override fun onNewToken(token: String) {
        CoroutineScope(Dispatchers.IO).launch {
            PushRegistrar.register(applicationContext, token, "fcm")
        }
    }

    override fun onMessageReceived(message: RemoteMessage) {
        val data = message.data
        val title = message.notification?.title ?: data["title"] ?: "AlphaLens 提醒"
        val text = message.notification?.body ?: data["text"] ?: "您有新的研究信号提醒"
        val id = data["notificationId"] ?: System.currentTimeMillis().toString()
        AlertNotifier.notify(applicationContext, id, title, text)
    }
}
