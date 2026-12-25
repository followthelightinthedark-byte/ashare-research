package com.alphalens.app.data

import kotlinx.serialization.Serializable

@Serializable
data class IndexQuote(
    val code: String = "",
    val name: String = "",
    val price: Double = 0.0,
    val pctChg: Double = 0.0,
    val turnover: Double = 0.0,
    val asOf: String = "",
    val stale: Boolean = false,
)

@Serializable
data class Breadth(
    val up: Int = 0,
    val down: Int = 0,
    val flat: Int = 0,
    val limitUp: Int = 0,
    val limitDown: Int = 0,
)

@Serializable
data class Regime(
    val label: String = "",
    val volatility: String = "",
    val note: String = "",
)

@Serializable
data class ModelSummary(
    val activeModels: Int = 0,
    val avgConfidence: Double = 0.0,
    val lastUpdate: String = "",
    val degraded: Boolean = false,
)

@Serializable
data class MarketOverview(
    val marketStatus: String = "",
    val indices: List<IndexQuote> = emptyList(),
    val breadth: Breadth = Breadth(),
    val regime: Regime = Regime(),
    val modelSummary: ModelSummary = ModelSummary(),
    val asOf: String = "",
    val source: String = "",
    val stale: Boolean = false,
)

@Serializable
data class StockBrief(
    val code: String = "",
    val name: String = "",
    val exchange: String = "",
    val board: String = "",
)

@Serializable
data class StockSnapshot(
    val code: String = "",
    val name: String = "",
    val board: String = "",
    val price: Double = 0.0,
    val pctChg: Double = 0.0,
    val open: Double = 0.0,
    val high: Double = 0.0,
    val low: Double = 0.0,
    val prevClose: Double = 0.0,
    val volume: Double = 0.0,
    val amount: Double = 0.0,
    val turnover: Double = 0.0,
    val volumeRatio: Double = 0.0,
    val change: Double = 0.0,
    val amplitude: Double = 0.0,
    val peDynamic: Double? = null,
    val pb: Double? = null,
    val totalMcap: Double? = null,
    val floatMcap: Double? = null,
    val pctChg60d: Double? = null,
    val pctChgYtd: Double? = null,
    val industry: String = "",
    val limitUpPrice: Double = 0.0,
    val limitDownPrice: Double = 0.0,
    val isSuspended: Boolean = false,
    val isST: Boolean = false,
    val asOf: String = "",
    val source: String = "",
    val stale: Boolean = false,
)

@Serializable
data class Bar(
    val time: String = "",
    val open: Double = 0.0,
    val high: Double = 0.0,
    val low: Double = 0.0,
    val close: Double = 0.0,
    val volume: Double = 0.0,
    val amount: Double = 0.0,
    val avgPrice: Double = 0.0,
)

@Serializable
data class ModelVote(
    val modelId: String = "",
    val displayName: String = "",
    val score: Double = 0.0,
    val weight: Double = 0.0,
    val status: String = "",
    val latencyMs: Int = 0,
)

@Serializable
data class FactorContribution(
    val factor: String = "",
    val label: String = "",
    val contribution: Double = 0.0,
    val direction: String = "",
    val category: String = "",
)

@Serializable
data class RiskFlag(
    val code: String = "",
    val label: String = "",
    val level: String = "",
    val detail: String = "",
)

@Serializable
data class ExpectedReturn(
    val point: Double = 0.0,
    val low: Double = 0.0,
    val high: Double = 0.0,
    val unit: String = "ratio",
)

@Serializable
data class Prediction(
    val code: String = "",
    val horizon: String = "",
    val score: Double = 0.0,
    val rankPct: Double = 0.0,
    val expectedReturn: ExpectedReturn = ExpectedReturn(),
    val confidence: Double = 0.0,
    val confidenceLabel: String = "",
    val modelAgreement: Double = 0.0,
    val regime: String = "",
    val modelVotes: List<ModelVote> = emptyList(),
    val drivers: List<FactorContribution> = emptyList(),
    val riskFlags: List<RiskFlag> = emptyList(),
    val asOf: String = "",
    val modelVersion: String = "",
    val featureVersion: String = "",
    val stale: Boolean = false,
    val disclaimer: String = "",
)

@Serializable
data class RankingItem(
    val rank: Int = 0,
    val code: String = "",
    val name: String = "",
    val board: String = "",
    val price: Double = 0.0,
    val pctChg: Double = 0.0,
    val score: Double = 0.0,
    val expectedReturn: Double = 0.0,
    val confidence: Double = 0.0,
    val riskLevel: String = "medium",
    val riskFlags: List<String> = emptyList(),
    val sparkline: List<Float> = emptyList(),
    val asOf: String = "",
)

@Serializable
data class RankingResponse(
    val horizon: String = "1d",
    val items: List<RankingItem> = emptyList(),
    val total: Int = 0,
    val asOf: String = "",
    val modelVersion: String = "",
    val stale: Boolean = false,
)

@Serializable
data class StreamTick(
    val type: String = "tick",
    val seq: Int = 0,
    val asOf: String = "",
    val market: MarketOverview = MarketOverview(),
    val top: List<RankingItem> = emptyList(),
    val quotes: List<StockSnapshot> = emptyList(),
)

@Serializable
data class PushNotification(
    val id: String = "",
    val alertId: String = "",
    val code: String = "",
    val title: String = "",
    val text: String = "",
    val createdAt: String = "",
)

@Serializable
data class ModelStatus(
    val modelId: String = "",
    val displayName: String = "",
    val version: String = "",
    val type: String = "",
    val status: String = "",
    val weight: Double = 0.0,
    val ic: Double = 0.0,
    val rankIc: Double = 0.0,
    val icir: Double = 0.0,
    val coverage: Double = 0.0,
    val latencyP95Ms: Int = 0,
    val lastTrainedAt: String = "",
    val note: String = "",
)

@Serializable
data class ModelCenter(
    val ensembleVersion: String = "",
    val ensembleMethod: String = "",
    val models: List<ModelStatus> = emptyList(),
    val regime: Regime = Regime(),
    val asOf: String = "",
    val disclaimer: String = "",
    val backtest: ModelBacktest? = null,
)

@Serializable
data class IcSummary(
    val n_days: Int = 0,
    val mean_ic: Double = 0.0,
    val icir: Double = 0.0,
    val positive_rate: Double = 0.0,
)

@Serializable
data class BacktestSummary(
    val n_periods: Int = 0,
    val annualized_return: Double = 0.0,
    val sharpe: Double = 0.0,
    val max_drawdown: Double = 0.0,
)

@Serializable
data class BacktestMetrics(
    val ic: IcSummary = IcSummary(),
    val rank_ic: IcSummary = IcSummary(),
    val backtest: BacktestSummary = BacktestSummary(),
)

@Serializable
data class ModelBacktest(
    val generated_at: String = "",
    val data_source: String = "",
    val note: String = "",
    val n_stocks: Int = 0,
    val n_days: Int = 0,
    val n_features: Int = 0,
    val models: Map<String, BacktestMetrics> = emptyMap(),
)

@Serializable
data class WatchlistItem(
    val code: String = "",
    val name: String = "",
    val group: String = "",
    val addedAt: String = "",
    val snapshot: StockSnapshot? = null,
    val prediction: Prediction? = null,
)

@Serializable
data class Alert(
    val id: String = "",
    val code: String = "",
    val type: String = "",
    val threshold: Double? = null,
    val enabled: Boolean = true,
    val createdAt: String = "",
    val lastTriggeredAt: String? = null,
)

@Serializable
data class StreamTicket(
    val ticket: String = "",
    val wsUrl: String = "",
    val sseUrl: String = "",
    val expiresIn: Int = 0,
    val topics: List<String> = emptyList(),
)

@Serializable
data class AuthResponse(
    val accessToken: String = "",
    val refreshToken: String = "",
    val expiresIn: Int = 0,
    val userId: String = "",
)
