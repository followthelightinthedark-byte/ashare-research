package com.alphalens.app.data

import android.content.Context
import kotlinx.serialization.decodeFromString
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json

/**
 * MVP 离线缓存：Room 保存最近一次市场概览/榜单。
 * 所有读写都是 suspend，Room 会自动切到后台线程；后续可扩展自选/预测缓存与迁移策略。
 */
object LocalCache {
    private const val KEY_OVERVIEW = "overview"
    private const val KEY_RANKINGS = "rankings"
    private val json = Json { ignoreUnknownKeys = true; isLenient = true }

    private suspend fun put(context: Context, key: String, value: String) {
        CacheDatabase.get(context).cacheDao().put(CacheEntity(key, value, System.currentTimeMillis()))
    }

    private suspend fun get(context: Context, key: String): String? = CacheDatabase.get(context).cacheDao().get(key)

    suspend fun saveOverview(context: Context, overview: MarketOverview) {
        put(context, KEY_OVERVIEW, json.encodeToString(overview))
    }

    suspend fun loadOverview(context: Context): MarketOverview? {
        val raw = get(context, KEY_OVERVIEW) ?: return null
        return runCatching { json.decodeFromString<MarketOverview>(raw) }.getOrNull()
    }

    suspend fun saveRankings(context: Context, rankings: RankingResponse) {
        put(context, KEY_RANKINGS, json.encodeToString(rankings))
    }

    suspend fun loadRankings(context: Context): RankingResponse? {
        val raw = get(context, KEY_RANKINGS) ?: return null
        return runCatching { json.decodeFromString<RankingResponse>(raw) }.getOrNull()
    }

    suspend fun clear(context: Context) {
        CacheDatabase.get(context).cacheDao().clear()
    }
}
