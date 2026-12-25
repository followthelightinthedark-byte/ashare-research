package com.alphalens.app.data

import android.content.Context
import java.util.concurrent.ConcurrentHashMap

/**
 * 本地提醒引擎：在前台 WebSocket tick 到来时评估价格/评分/风险提醒。
 * 说明：这是前台本地通知；真正的后台/离线推送需要服务端 + FCM/国内厂商通道。
 */
object AlertEngine {
    private const val COOLDOWN_MS = 60_000L
    @Volatile
    private var alerts: List<Alert> = emptyList()
    private val lastTriggered = ConcurrentHashMap<String, Long>()

    fun setAlerts(list: List<Alert>) {
        alerts = list.filter { it.enabled }
    }

    fun evaluate(context: Context, tick: StreamTick) {
        if (alerts.isEmpty()) return
        val quotes = tick.quotes.associateBy { it.code }
        val tops = tick.top.associateBy { it.code }
        val now = System.currentTimeMillis()
        for (alert in alerts) {
            if (now - (lastTriggered[alert.id] ?: 0L) < COOLDOWN_MS) continue
            val quote = quotes[alert.code]
            val top = tops[alert.code]
            val price = quote?.price ?: top?.price ?: continue
            val name = quote?.name ?: top?.name ?: alert.code
            val signal = AlertRules.evaluate(alert, price, name, top) ?: continue
            lastTriggered[alert.id] = now
            AlertNotifier.notify(context, alert, signal.title, signal.text)
        }
    }
}
