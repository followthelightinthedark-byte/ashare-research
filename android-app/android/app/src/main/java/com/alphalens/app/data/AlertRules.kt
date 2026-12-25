package com.alphalens.app.data

data class AlertSignal(val title: String, val text: String)

/**
 * 纯 Kotlin 提醒规则，便于 JVM 单元测试；不依赖 Android Context。
 */
object AlertRules {
    fun evaluate(alert: Alert, price: Double?, name: String?, top: RankingItem?): AlertSignal? {
        if (!alert.enabled) return null
        val displayName = name ?: top?.name ?: alert.code
        val threshold = alert.threshold
        return when (alert.type) {
            "price_above" -> if (price != null && threshold != null && price >= threshold) {
                AlertSignal(
                    "$displayName · 价格上破 $threshold",
                    "最新价 ${"%.2f".format(price)}，触发价格提醒（研究信号，不构成投资建议）",
                )
            } else null
            "price_below" -> if (price != null && threshold != null && price <= threshold) {
                AlertSignal(
                    "$displayName · 价格下破 $threshold",
                    "最新价 ${"%.2f".format(price)}，触发价格提醒（研究信号，不构成投资建议）",
                )
            } else null
            "score_above" -> if (top != null && threshold != null && top.score >= threshold) {
                AlertSignal(
                    "$displayName · 评分上穿 ${threshold.toInt()}",
                    "综合评分 ${top.score.toInt()}，置信度 ${top.confidence.toInt()}（研究信号，不构成投资建议）",
                )
            } else null
            "score_below" -> if (top != null && threshold != null && top.score <= threshold) {
                AlertSignal(
                    "$displayName · 评分下穿 ${threshold.toInt()}",
                    "综合评分 ${top.score.toInt()}，置信度 ${top.confidence.toInt()}（研究信号，不构成投资建议）",
                )
            } else null
            "risk_event" -> if (top != null && (top.riskLevel == "high" || top.riskLevel == "medium")) {
                AlertSignal(
                    "$displayName · 风险事件提醒",
                    "风险等级 ${top.riskLevel} · 标签 ${top.riskFlags.joinToString("、").ifBlank { "无" }}（研究信号，不构成投资建议）",
                )
            } else null
            else -> null
        }
    }
}
