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
            var triggered = false
            var title = ""
            var text = ""
            when (alert.type) {
                "price_above" -> if (alert.threshold != null && price >= alert.threshold) {
                    triggered = true
                    title = "$name · 价格上破 ${alert.threshold}"
                    text = "最新价 ${"%.2f".format(price)}，触发价格提醒（研究信号，不构成投资建议）"
                }
                "price_below" -> if (alert.threshold != null && price <= alert.threshold) {
                    triggered = true
                    title = "$name · 价格下破 ${alert.threshold}"
                    text = "最新价 ${"%.2f".format(price)}，触发价格提醒（研究信号，不构成投资建议）"
                }
                "score_above" -> if (top != null && alert.threshold != null && top.score >= alert.threshold) {
                    triggered = true
                    title = "$name · 评分上穿 ${alert.threshold.toInt()}"
                    text = "综合评分 ${top.score.toInt()}，置信度 ${top.confidence.toInt()}（研究信号，不构成投资建议）"
                }
                "score_below" -> if (top != null && alert.threshold != null && top.score <= alert.threshold) {
                    triggered = true
                    title = "$name · 评分下穿 ${alert.threshold.toInt()}"
                    text = "综合评分 ${top.score.toInt()}，置信度 ${top.confidence.toInt()}（研究信号，不构成投资建议）"
                }
                "risk_event" -> if (top != null && (top.riskLevel == "high" || top.riskLevel == "medium")) {
                    triggered = true
                    title = "$name · 风险事件提醒"
                    text = "风险等级 ${top.riskLevel} · 标签 ${top.riskFlags.joinToString("、").ifBlank { "无" }}（研究信号，不构成投资建议）"
                }
            }
            if (triggered) {
                lastTriggered[alert.id] = now
                AlertNotifier.notify(context, alert, title, text)
            }
        }
    }
}
