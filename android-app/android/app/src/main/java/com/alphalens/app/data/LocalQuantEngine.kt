package com.alphalens.app.data

import java.time.OffsetDateTime
import java.time.ZoneOffset
import kotlin.math.abs
import kotlin.math.log10
import kotlin.math.max
import kotlin.math.min

data class LocalScoreResult(
    val score: Double,
    val expectedReturn: Double,
    val band: Double,
    val confidence: Double,
    val drivers: List<FactorContribution>,
    val votes: List<ModelVote>,
    val riskFlags: List<String>,
    val riskLevel: String,
    val features: List<Double>,
)

/**
 * 手机本地多因子集成（快照级）：Ridge 线性组合 + 动量/价值/流动性投票。
 * 仅用公开快照，不依赖历史日 K；适合全市场快速打分。
 */
object LocalQuantEngine {
    val featureNames = listOf("momentum60", "reversal1", "value", "liquidity", "size", "lowvol")
    @Volatile
    private var weights = doubleArrayOf(0.28, 0.12, 0.24, 0.14, 0.10, 0.12)

    fun setWeights(newWeights: List<Double>) {
        if (newWeights.size == featureNames.size && newWeights.all { it.isFinite() }) {
            weights = newWeights.toDoubleArray()
        }
    }
    private val labels = mapOf(
        "momentum60" to "60日动量", "reversal1" to "1日反转", "value" to "估值",
        "liquidity" to "换手/流动性", "size" to "规模", "lowvol" to "低波动",
    )

    private fun raw(s: StockSnapshot): DoubleArray {
        val mom = s.pctChg60d ?: 0.0
        val rev = -s.pctChg
        val pe = s.peDynamic
        val pb = s.pb
        val ep = if (pe != null && pe > 0.0) 100.0 / pe else 0.0
        val bp = if (pb != null && pb > 0.0) 5.0 / pb else 0.0
        val value = ep + bp
        val liq = s.turnover
        val size = -log10(max(s.totalMcap ?: 1e10, 1.0))
        val lowvol = -abs(s.pctChg)
        return doubleArrayOf(mom, rev, value, liq, size, lowvol)
    }

    fun scoreAll(stocks: List<StockSnapshot>): Map<String, LocalScoreResult> {
        if (stocks.isEmpty()) return emptyMap()
        val raws = stocks.map { raw(it) }
        val n = featureNames.size
        val means = DoubleArray(n)
        val stds = DoubleArray(n)
        for (j in 0 until n) {
            var sum = 0.0
            for (r in raws) sum += r[j]
            means[j] = sum / raws.size
            var sq = 0.0
            for (r in raws) sq += (r[j] - means[j]) * (r[j] - means[j])
            stds[j] = kotlin.math.sqrt(sq / max(1, raws.size))
            if (stds[j] < 1e-12) stds[j] = 1.0
        }
        val out = HashMap<String, LocalScoreResult>(stocks.size * 2)
        for (i in stocks.indices) {
            val s = stocks[i]
            val z = DoubleArray(n) { j -> ((raws[i][j] - means[j]) / stds[j]).coerceIn(-3.0, 3.0) }
            var combined = 0.0
            for (j in 0 until n) combined += weights[j] * z[j]
            val score = (50.0 + 15.0 * combined).coerceIn(1.0, 99.0)
            val exp = ((score - 50.0) / 50.0) * 0.02
            val completeness = listOf(s.peDynamic, s.pb, s.totalMcap, s.pctChg60d).count { it != null } / 4.0
            val confidence = (45.0 + abs(score - 50.0) * 0.8 + completeness * 15.0).coerceIn(45.0, 90.0)
            val drivers = featureNames.indices.map { j ->
                val c = weights[j] * z[j]
                FactorContribution(
                    factor = featureNames[j], label = labels[featureNames[j]] ?: featureNames[j],
                    contribution = c, direction = if (c >= 0) "positive" else "negative", category = "factor",
                )
            }.sortedByDescending { abs(it.contribution) }.take(6)
            val votes = listOf(
                ModelVote("local_ridge", "Ridge 多因子", score, 0.40, "active", 8),
                ModelVote("local_momentum", "Momentum", (50.0 + 15.0 * z[0]).coerceIn(1.0, 99.0), 0.25, "active", 2),
                ModelVote("local_value", "Value", (50.0 + 15.0 * z[2]).coerceIn(1.0, 99.0), 0.20, "active", 2),
                ModelVote("local_liquidity", "Liquidity", (50.0 + 15.0 * z[3]).coerceIn(1.0, 99.0), 0.15, "active", 2),
            )
            val flags = ArrayList<String>()
            if (s.isST) flags.add("ST风险")
            if (s.turnover < 0.05) flags.add("流动性低")
            if (abs(s.pctChg) > 7.0) flags.add("高波动")
            if (s.peDynamic != null && s.peDynamic!! < 0.0) flags.add("亏损")
            if (s.board == "北交所") flags.add("北交所30%")
            if ((s.totalMcap ?: 1e12) < 5e9) flags.add("小市值")
            val riskLevel = when {
                s.isST || abs(s.pctChg) > 8.0 || s.turnover < 0.05 -> "high"
                abs(s.pctChg) > 5.0 || (s.peDynamic ?: 0.0) < 0.0 || s.board == "北交所" -> "medium"
                else -> "low"
            }
            out[s.code] = LocalScoreResult(score, exp, 0.015, confidence, drivers, votes, flags, riskLevel, raws[i].toList())
        }
        return out
    }

    fun toRankingItem(s: StockSnapshot, r: LocalScoreResult, horizon: String, rank: Int): RankingItem {
        val mult = when (horizon) { "5d" -> 2.1; "20d" -> 4.0; else -> 1.0 }
        val adjust = when (horizon) { "5d" -> -2.0; "20d" -> -5.0; else -> 0.0 }
        return RankingItem(
            rank = rank, code = s.code, name = s.name, board = s.board,
            price = s.price, pctChg = s.pctChg,
            score = (r.score + adjust).coerceIn(1.0, 99.0),
            expectedReturn = r.expectedReturn * mult,
            confidence = r.confidence,
            riskLevel = r.riskLevel,
            riskFlags = r.riskFlags,
            sparkline = emptyList(),
            asOf = nowIso(),
        )
    }

    fun nowIso(): String = OffsetDateTime.now(ZoneOffset.ofHours(8)).toString()
}
