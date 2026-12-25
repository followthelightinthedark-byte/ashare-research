package com.alphalens.app.data

import com.alphalens.app.BuildConfig
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.Serializable
import kotlinx.serialization.decodeFromString
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import java.net.URLEncoder
import java.util.concurrent.TimeUnit

@Serializable
private data class WatchRequest(val code: String)

@Serializable
private data class AlertRequest(val code: String, val type: String, val threshold: Double? = null)

@Serializable
private data class AckRequest(val id: String)

@Serializable
private data class PushRegisterRequest(val deviceId: String, val pushToken: String, val provider: String)

class ApiException(val status: Int, val errorCode: String, message: String) : Exception(message)

/**
 * MVP 网络层：OkHttp + kotlinx.serialization，直接对齐 docs/api_spec.yaml。
 * 生产版可替换为 Retrofit + 拦截器/证书固定/刷新 token，方法签名不变。
 */
object AlphaLensApi {
    private val json = Json { ignoreUnknownKeys = true; isLenient = true }
    private val mediaType = "application/json; charset=utf-8".toMediaType()
    private val client = OkHttpClient.Builder()
        .connectTimeout(4, TimeUnit.SECONDS)
        .readTimeout(8, TimeUnit.SECONDS)
        .writeTimeout(8, TimeUnit.SECONDS)
        .build()
    @Volatile
    private var base = BuildConfig.API_BASE_URL.trimEnd('/')
    @Volatile
    private var authToken = "demo"

    fun setBaseUrl(url: String) {
        base = ServerConfig.normalize(url)
    }

    fun currentBaseUrl(): String = base

    fun setAuthToken(token: String) {
        authToken = token.trim().ifEmpty { "demo" }
    }

    fun wsUrl(): String {
        val b = base
        val wsBase = when {
            b.startsWith("https://") -> "wss://" + b.removePrefix("https://")
            b.startsWith("http://") -> "ws://" + b.removePrefix("http://")
            else -> b
        }
        return wsBase + "/v1/stream"
    }

    fun sseUrl(): String = base + "/v1/stream/sse"

    private fun execute(method: String, path: String, body: String? = null): String {
        val builder = Request.Builder()
            .url(base + path)
            .header("Authorization", "Bearer $authToken")
            .header("Accept", "application/json")
        when (method) {
            "POST" -> builder.post((body ?: "{}").toRequestBody(mediaType))
            "DELETE" -> builder.delete()
            else -> builder.get()
        }
        client.newCall(builder.build()).execute().use { resp ->
            val raw = resp.body?.string().orEmpty()
            if (!resp.isSuccessful) {
                val code = runCatching { json.decodeFromString<Map<String, String>>(raw)["code"] }.getOrNull() ?: "HTTP_${resp.code}"
                throw ApiException(resp.code, code, raw.ifBlank { "HTTP ${resp.code}" })
            }
            return raw
        }
    }

    private fun enc(value: String): String = URLEncoder.encode(value, "UTF-8")

    suspend fun getOverview(): MarketOverview = withContext(Dispatchers.IO) {
        json.decodeFromString(execute("GET", "/v1/market/overview"))
    }

    suspend fun getRankings(horizon: String = "1d", board: String = "all", minConfidence: Int = 0, limit: Int = 50): RankingResponse = withContext(Dispatchers.IO) {
        json.decodeFromString(execute("GET", "/v1/rankings?horizon=${enc(horizon)}&board=${enc(board)}&minConfidence=$minConfidence&limit=$limit"))
    }

    suspend fun getSnapshot(code: String): StockSnapshot = withContext(Dispatchers.IO) {
        json.decodeFromString(execute("GET", "/v1/stocks/$code/snapshot"))
    }

    suspend fun getBars(code: String, interval: String = "1m", limit: Int = 60): List<Bar> = withContext(Dispatchers.IO) {
        json.decodeFromString(execute("GET", "/v1/stocks/$code/bars?interval=${enc(interval)}&limit=$limit"))
    }

    suspend fun getPrediction(code: String, horizon: String = "1d"): Prediction = withContext(Dispatchers.IO) {
        json.decodeFromString(execute("GET", "/v1/stocks/$code/prediction?horizon=${enc(horizon)}"))
    }

    suspend fun getModels(): ModelCenter = withContext(Dispatchers.IO) {
        json.decodeFromString(execute("GET", "/v1/models/status"))
    }

    suspend fun getWatchlist(): List<WatchlistItem> = withContext(Dispatchers.IO) {
        json.decodeFromString(execute("GET", "/v1/watchlist"))
    }

    suspend fun addWatch(code: String): WatchlistItem = withContext(Dispatchers.IO) {
        json.decodeFromString(execute("POST", "/v1/watchlist", json.encodeToString(WatchRequest(code))))
    }

    suspend fun removeWatch(code: String) {
        withContext(Dispatchers.IO) { execute("DELETE", "/v1/watchlist/$code") }
    }

    suspend fun getAlerts(): List<Alert> = withContext(Dispatchers.IO) {
        json.decodeFromString(execute("GET", "/v1/alerts"))
    }

    suspend fun addAlert(code: String, type: String, threshold: Double? = null): Alert = withContext(Dispatchers.IO) {
        json.decodeFromString(execute("POST", "/v1/alerts", json.encodeToString(AlertRequest(code, type, threshold))))
    }

    suspend fun removeAlert(id: String) {
        withContext(Dispatchers.IO) { execute("DELETE", "/v1/alerts/$id") }
    }

    suspend fun getPendingNotifications(): List<PushNotification> = withContext(Dispatchers.IO) {
        json.decodeFromString(execute("GET", "/v1/notifications/pending"))
    }

    suspend fun ackNotification(id: String) {
        withContext(Dispatchers.IO) { execute("POST", "/v1/notifications/ack", json.encodeToString(AckRequest(id))) }
    }

    suspend fun registerPush(deviceId: String, pushToken: String, provider: String) {
        withContext(Dispatchers.IO) {
            execute("POST", "/v1/push/register", json.encodeToString(PushRegisterRequest(deviceId, pushToken, provider)))
        }
    }
}
