package com.alphalens.app.data

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Test

class AlertRulesTest {
    private fun alert(type: String, threshold: Double? = null, enabled: Boolean = true) =
        Alert(id = "a1", code = "600519", type = type, threshold = threshold, enabled = enabled)

    private fun top(score: Double = 82.0, risk: String = "low", flags: List<String> = emptyList()) =
        RankingItem(code = "600519", name = "贵州茅台", score = score, confidence = 78.0, riskLevel = risk, riskFlags = flags)

    @Test
    fun priceAboveTriggersAtOrAboveThreshold() {
        assertNull(AlertRules.evaluate(alert("price_above", 100.0), 99.9, "贵州茅台", null))
        assertNotNull(AlertRules.evaluate(alert("price_above", 100.0), 100.0, "贵州茅台", null))
        assertNotNull(AlertRules.evaluate(alert("price_above", 100.0), 101.0, "贵州茅台", null))
    }

    @Test
    fun priceBelowTriggersAtOrBelowThreshold() {
        assertNull(AlertRules.evaluate(alert("price_below", 10.0), 10.1, "平安银行", null))
        assertNotNull(AlertRules.evaluate(alert("price_below", 10.0), 10.0, "平安银行", null))
    }

    @Test
    fun scoreAndRiskRulesUseRankingItem() {
        assertNull(AlertRules.evaluate(alert("score_above", 85.0), 100.0, "贵州茅台", top(84.0)))
        assertNotNull(AlertRules.evaluate(alert("score_above", 85.0), 100.0, "贵州茅台", top(85.0)))
        assertNotNull(AlertRules.evaluate(alert("risk_event"), 100.0, "宁德时代", top(risk = "medium", flags = listOf("高波动"))))
        assertNull(AlertRules.evaluate(alert("risk_event"), 100.0, "贵州茅台", top(risk = "low")))
    }

    @Test
    fun disabledAlertNeverTriggers() {
        assertNull(AlertRules.evaluate(alert("price_above", 1.0, enabled = false), 100.0, "贵州茅台", null))
    }
}
