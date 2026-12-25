package com.alphalens.app.data

import kotlinx.serialization.decodeFromString
import kotlinx.serialization.json.Json
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Test

class ModelsTest {
    private val json = Json { ignoreUnknownKeys = true; isLenient = true }

    @Test
    fun streamTickDecodesQuotesAndTop() {
        val raw = """
            {"type":"tick","seq":1,"asOf":"2026-12-26T00:00:00+08:00",
             "market":{"marketStatus":"trading","indices":[],"asOf":"x","source":"MOCK_DEMO"},
             "top":[{"rank":1,"code":"600519","name":"贵州茅台","score":82,"confidence":78,"riskLevel":"low"}],
             "quotes":[{"code":"600519","name":"贵州茅台","price":1520.0,"pctChg":0.85}]}
        """.trimIndent()
        val tick = json.decodeFromString<StreamTick>(raw)
        assertEquals("tick", tick.type)
        assertEquals(1, tick.top.size)
        assertEquals(1, tick.quotes.size)
        assertEquals("600519", tick.quotes[0].code)
        assertEquals(82.0, tick.top[0].score, 0.001)
    }

    @Test
    fun modelCenterDecodesBacktest() {
        val raw = """
            {"ensembleVersion":"v1","ensembleMethod":"dynamic_icir_weighted_rank","asOf":"x",
             "models":[],
             "backtest":{"data_source":"SYNTHETIC_DEMO","n_stocks":120,"n_days":360,"n_features":36,
               "models":{"ridge":{"ic":{"n_days":10,"mean_ic":0.04,"icir":0.5},"rank_ic":{"mean_ic":0.05},"backtest":{"annualized_return":0.1,"sharpe":1.0,"max_drawdown":-0.05}}}}}
        """.trimIndent()
        val center = json.decodeFromString<ModelCenter>(raw)
        assertNotNull(center.backtest)
        assertEquals("SYNTHETIC_DEMO", center.backtest?.data_source)
        assertEquals(0.04, center.backtest?.models?.get("ridge")?.ic?.mean_ic ?: 0.0, 0.0001)
    }
}
