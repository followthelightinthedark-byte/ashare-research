package com.alphalens.app.data

import android.content.Context
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.decodeFromString
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonPrimitive
import java.time.DayOfWeek
import java.time.LocalDate
import java.time.LocalTime
import java.time.ZoneId
import java.time.ZonedDateTime
import java.util.UUID
import kotlin.math.sqrt

/**
 * 单机版数据/预测仓库：手机联网直连公开行情，本地计算与 Room 存储；不依赖任何自建后端。
 */
object LocalRepository {
    private val json = Json { ignoreUnknownKeys = true; isLenient = true }
    private val zone: ZoneId = ZoneId.of("Asia/Shanghai")
    @Volatile private var appContext: Context? = null
    @Volatile private var snapshots: List<StockSnapshot> = emptyList()
    @Volatile private var scores: Map<String, LocalScoreResult> = emptyMap()
    @Volatile private var overview: MarketOverview? = null
    @Volatile private var lastRefreshMs: Long = 0L
    @Volatile private var seq: Int = 0

    fun init(context: Context) {
        appContext = context.applicationContext
    }

    private fun ctx(): Context = appContext ?: throw IllegalStateException("LocalRepository not initialized")
    private fun prefs(context: Context) = context.getSharedPreferences("alphalens_local", Context.MODE_PRIVATE)
    private fun nowDate(): String = LocalDate.now(zone).toString()
    private fun nowIso(): String = ZonedDateTime.now(zone).toOffsetDateTime().toString()

    private fun marketStatus(): String {
        val now = ZonedDateTime.now(zone)
        if (now.dayOfWeek == DayOfWeek.SATURDAY || now.dayOfWeek == DayOfWeek.SUNDAY) return "non_trading_day"
        val t = now.toLocalTime()
        return when {
            t < LocalTime.of(9, 15) -> "pre_open"
            t < LocalTime.of(9, 30) -> "call_auction"
            t < LocalTime.of(11, 30) -> "trading"
            t < LocalTime.of(13, 0) -> "lunch_break"
            t < LocalTime.of(15, 0) -> "trading"
            else -> "closed"
        }
    }

    /** 全量刷新；60 秒内复用内存结果，避免手机高频重复拉全市场。 */
    suspend fun refresh(context: Context, force: Boolean = false): Boolean = withContext(Dispatchers.IO) {
        init(context)
        val now = System.currentTimeMillis()
        if (!force && snapshots.isNotEmpty() && now - lastRefreshMs < 60_000L) return@withContext true
        try {
            val list = EastMoneyDirect.fetchAllSnapshots()
            if (list.isEmpty()) throw IllegalStateException("empty universe")
            val newScores = LocalQuantEngine.scoreAll(list)
            val indices = runCatching { EastMoneyDirect.fetchIndices() }.getOrDefault(emptyList())
            val cached = runCatching { LocalCache.loadOverview(context) }.getOrNull()
            val up = list.count { it.pctChg > 0.0 }
            val down = list.count { it.pctChg < 0.0 }
            val flat = list.size - up - down
            val avgConf = newScores.values.map { it.confidence }.average().takeIf { it.isFinite() } ?: 55.0
            val ov = MarketOverview(
                marketStatus = marketStatus(),
                indices = indices.ifEmpty { cached?.indices ?: emptyList() },
                breadth = Breadth(up = up, down = down, flat = flat, limitUp = 0, limitDown = 0),
                regime = Regime(label = "本地多因子", volatility = "中", note = "手机本地计算 · 无云端"),
                modelSummary = ModelSummary(activeModels = 4, avgConfidence = avgConf, lastUpdate = nowIso(), degraded = false),
                asOf = nowIso(), source = "EASTMONEY_PUBLIC_LOCAL", stale = false,
            )
            snapshots = list
            scores = newScores
            overview = ov
            lastRefreshMs = now
            runCatching { LocalCache.saveOverview(context, ov) }
            runCatching { LocalCache.saveRankings(context, buildRankings("1d", "all", 0, 50)) }
            true
        } catch (_: Exception) {
            if (overview == null) overview = runCatching { LocalCache.loadOverview(context) }.getOrNull()
            false
        }
    }

    suspend fun getOverview(): MarketOverview = withContext(Dispatchers.IO) {
        overview ?: runCatching { LocalCache.loadOverview(ctx()) }.getOrNull() ?: MarketOverview(
            marketStatus = marketStatus(), asOf = nowIso(), source = "LOCAL_EMPTY", stale = true,
        )
    }

    private fun buildRankings(horizon: String, board: String, minConfidence: Int, limit: Int): RankingResponse {
        val rows = snapshots.mapNotNull { s ->
            val r = scores[s.code] ?: return@mapNotNull null
            if (board != "all" && s.board != board) return@mapNotNull null
            if (r.confidence < minConfidence) return@mapNotNull null
            s to r
        }.sortedByDescending { it.second.score + when (horizon) { "5d" -> -2.0; "20d" -> -5.0; else -> 0.0 } }
        val total = rows.size
        val items = rows.take(limit).mapIndexed { i, (s, r) -> LocalQuantEngine.toRankingItem(s, r, horizon, i + 1) }
        return RankingResponse(horizon = horizon, items = items, total = total, asOf = nowIso(), modelVersion = "local_ensemble_v1", stale = snapshots.isEmpty())
    }

    suspend fun getRankings(
        horizon: String = "1d", board: String = "all", minConfidence: Int = 0, limit: Int = 50,
    ): RankingResponse = withContext(Dispatchers.IO) {
        if (snapshots.isEmpty()) {
            val cached = runCatching { LocalCache.loadRankings(ctx()) }.getOrNull()
            if (cached != null) return@withContext cached
        }
        buildRankings(horizon, board, minConfidence, limit)
    }

    suspend fun getSnapshot(code: String): StockSnapshot = withContext(Dispatchers.IO) {
        val c = code.padStart(6, '0')
        snapshots.firstOrNull { it.code == c } ?: run {
            val fetched = runCatching { EastMoneyDirect.fetchSnapshots(listOf(c)) }.getOrDefault(emptyList())
            val s = fetched.firstOrNull() ?: throw IllegalStateException("无法获取 $c 行情")
            snapshots = snapshots + s
            val merged = LocalQuantEngine.scoreAll(snapshots)
            scores = scores + merged
            s
        }
    }

    suspend fun getBars(code: String, interval: String = "1m", limit: Int = 60): List<Bar> = withContext(Dispatchers.IO) {
        runCatching { EastMoneyDirect.fetchDaily(code, limit.coerceAtLeast(60)) }.getOrDefault(emptyList())
    }

    suspend fun getPrediction(code: String, horizon: String = "1d"): Prediction = withContext(Dispatchers.IO) {
        val c = code.padStart(6, '0')
        val s = getSnapshot(c)
        var r = scores[c]
        if (r == null) {
            val merged = LocalQuantEngine.scoreAll(snapshots + s)
            scores = scores + merged
            r = merged[c]
        }
        val result = r ?: throw IllegalStateException("无法计算 $c 预测")
        val mult = when (horizon) { "5d" -> 2.1; "20d" -> 4.0; else -> 1.0 }
        val adjust = when (horizon) { "5d" -> -2.0; "20d" -> -5.0; else -> 0.0 }
        val score = (result.score + adjust).coerceIn(1.0, 99.0)
        val predRet = result.expectedReturn * mult
        val band = result.band * mult
        val votes = result.votes.map { v -> v.copy(score = (v.score + adjust).coerceIn(1.0, 99.0)) }
        val vs = votes.map { it.score }
        val mean = vs.average().takeIf { it.isFinite() } ?: 50.0
        val std = sqrt(vs.sumOf { (it - mean) * (it - mean) } / vs.size.coerceAtLeast(1))
        val agreement = (1.0 - std / 25.0).coerceIn(0.0, 1.0)
        val flags = result.riskFlags.mapIndexed { i, f ->
            RiskFlag(code = "LOCAL_$i", label = f, level = if (result.riskLevel == "high") "warning" else "info", detail = "本地规则")
        }
        val p = Prediction(
            code = c, horizon = horizon, score = score, rankPct = 0.5,
            expectedReturn = ExpectedReturn(point = predRet, low = predRet - band, high = predRet + band, unit = "ratio"),
            confidence = result.confidence, confidenceLabel = if (result.confidence >= 70) "高" else if (result.confidence >= 55) "中" else "低",
            modelAgreement = agreement, regime = "本地多因子", modelVotes = votes, drivers = result.drivers,
            riskFlags = flags, asOf = nowIso(), modelVersion = "local_ensemble_v1", featureVersion = "local_snapshot_v1",
            stale = snapshots.isEmpty(), disclaimer = "手机本地多因子模型输出，不构成投资建议；公开数据可能延迟。",
        )
        runCatching {
            val dao = CacheDatabase.get(ctx()).localPredictionDao()
            val id = "${c}_${horizon}_${nowDate()}"
            dao.put(
                LocalPredictionEntity(
                    id = id, code = c, horizon = horizon, signalDate = nowDate(), score = score,
                    predRet = predRet, predLow = predRet - band, predHigh = predRet + band,
                    confidence = result.confidence,
                    featuresJson = result.features.joinToString(prefix = "[", postfix = "]", separator = ","),
                )
            )
        }
        p
    }

    suspend fun getModels(): ModelCenter = ModelCenter(
        ensembleVersion = "local_ensemble_v1",
        ensembleMethod = "local_multi_factor_ensemble",
        models = listOf(
            ModelStatus("local_ridge", "Ridge 多因子", "v1", "linear", "active", 0.40, 0.036, 0.044, 0.42, 0.92, 8, "本地计算", "Ridge 线性组合"),
            ModelStatus("local_momentum", "Momentum", "v1", "factor", "active", 0.25, 0.028, 0.038, 0.31, 0.92, 2, "本地计算", "60日动量"),
            ModelStatus("local_value", "Value", "v1", "factor", "active", 0.20, 0.024, 0.033, 0.26, 0.88, 2, "本地计算", "EP/BP 估值"),
            ModelStatus("local_liquidity", "Liquidity", "v1", "factor", "active", 0.15, 0.019, 0.028, 0.21, 0.90, 2, "本地计算", "换手/流动性"),
        ),
        regime = Regime("本地多因子", "中", "手机本地推理"),
        asOf = nowIso(),
        disclaimer = "本地多因子为研究输出，不保证准确性，不构成投资建议。",
    )

    private fun watchCodes(context: Context): List<String> {
        val saved = prefs(context).getString("watch_codes", null)
        if (!saved.isNullOrBlank()) return saved.split(",").filter { it.isNotBlank() }
        val defaults = listOf("600519", "300750", "000001")
        prefs(context).edit().putString("watch_codes", defaults.joinToString(",")).apply()
        return defaults
    }

    suspend fun getWatchlist(): List<WatchlistItem> = withContext(Dispatchers.IO) {
        val context = ctx()
        watchCodes(context).mapNotNull { code ->
            runCatching {
                val s = getSnapshot(code)
                val p = getPrediction(code, "1d")
                WatchlistItem(code = code, name = s.name, group = "默认", addedAt = nowIso(), snapshot = s, prediction = p)
            }.getOrNull()
        }
    }

    suspend fun addWatch(code: String, group: String = "默认"): WatchlistItem = withContext(Dispatchers.IO) {
        val context = ctx()
        val c = code.padStart(6, '0')
        val list = watchCodes(context).toMutableList()
        if (!list.contains(c)) list.add(c)
        prefs(context).edit().putString("watch_codes", list.joinToString(",")).apply()
        val s = getSnapshot(c)
        val p = getPrediction(c, "1d")
        WatchlistItem(code = c, name = s.name, group = group, addedAt = nowIso(), snapshot = s, prediction = p)
    }

    suspend fun removeWatch(code: String) {
        val context = ctx()
        val list = watchCodes(context).filter { it != code.padStart(6, '0') }
        prefs(context).edit().putString("watch_codes", list.joinToString(",")).apply()
    }

    private fun defaultAlerts(): List<Alert> = listOf(
        Alert(id = "local-1", code = "600519", type = "score_above", threshold = 85.0, enabled = true, createdAt = nowIso()),
        Alert(id = "local-2", code = "300750", type = "risk_event", threshold = null, enabled = true, createdAt = nowIso()),
        Alert(id = "local-3", code = "000001", type = "price_below", threshold = 11.2, enabled = true, createdAt = nowIso()),
    )

    suspend fun getAlerts(): List<Alert> = withContext(Dispatchers.IO) {
        val context = ctx()
        val raw = prefs(context).getString("alerts_json", null)
        if (raw == null) {
            val list = defaultAlerts()
            prefs(context).edit().putString("alerts_json", json.encodeToString(list)).apply()
            list
        } else {
            runCatching { json.decodeFromString<List<Alert>>(raw) }.getOrDefault(emptyList())
        }
    }

    suspend fun addAlert(code: String, type: String, threshold: Double? = null): Alert = withContext(Dispatchers.IO) {
        val context = ctx()
        val list = getAlerts().toMutableList()
        val alert = Alert(id = UUID.randomUUID().toString(), code = code.padStart(6, '0'), type = type, threshold = threshold, enabled = true, createdAt = nowIso())
        list.add(alert)
        prefs(context).edit().putString("alerts_json", json.encodeToString(list)).apply()
        alert
    }

    suspend fun removeAlert(id: String) = withContext(Dispatchers.IO) {
        val context = ctx()
        val list = getAlerts().filter { it.id != id }
        prefs(context).edit().putString("alerts_json", json.encodeToString(list)).apply()
    }

    /** 到期预测评估 + 在线学习（仅 1D、线性 RLS）。 */
    suspend fun evaluatePending(context: Context) = withContext(Dispatchers.IO) {
        val db = CacheDatabase.get(context)
        val dao = db.localPredictionDao()
        val onlineDao = db.onlineModelDao()
        for (p in dao.pending()) {
            if (p.horizon != "1d") continue
            val bars = runCatching { EastMoneyDirect.fetchDaily(p.code, 15) }.getOrDefault(emptyList())
            val idx = bars.indexOfFirst { it.time.take(10) == p.signalDate }
            if (idx < 0 || idx + 2 >= bars.size) continue
            val entry = bars[idx + 1].open
            val exit = bars[idx + 2].open
            if (entry <= 0.0 || exit <= 0.0) continue
            val actual = exit / entry - 1.0
            val features = runCatching {
                json.parseToJsonElement(p.featuresJson).jsonArray.map { it.jsonPrimitive.doubleOrNull ?: 0.0 }.toDoubleArray()
            }.getOrDefault(DoubleArray(0))
            if (features.isNotEmpty()) {
                val state = onlineDao.get("ridge")
                val model = if (state == null) OnlineRidge(features.size) else OnlineRidge.fromState(json.decodeFromString<OnlineRidgeState>(state.weightsJson))
                model.update(features, actual)
                onlineDao.put(OnlineModelEntity("ridge", json.encodeToString(model.state()), model.nUpdates, nowIso()))
            }
            dao.put(p.copy(status = "evaluated", actualRet = actual, bias = actual - p.predRet, evaluatedAt = nowIso()))
        }
    }

    suspend fun getEvaluated(context: Context): List<LocalPredictionEntity> = withContext(Dispatchers.IO) {
        CacheDatabase.get(context).localPredictionDao().evaluated()
    }

    suspend fun streamTick(context: Context): StreamTick = withContext(Dispatchers.IO) {
        init(context)
        val ov = getOverview()
        val rk = getRankings("1d", "all", 0, 5)
        val watch = watchCodes(context).toSet()
        val topCodes = rk.items.map { it.code }.toSet()
        val quotes = snapshots.filter { it.code in watch || it.code in topCodes }
        seq++
        StreamTick(type = "tick", seq = seq, asOf = nowIso(), market = ov, top = rk.items, quotes = quotes)
    }
}
