package com.alphalens.app.data

import android.content.Context
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.contentOrNull
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.OkHttpClient
import okhttp3.Request
import java.security.MessageDigest
import java.util.concurrent.TimeUnit

/**
 * 从公开 GitHub raw 静态文件检查/下载本地模型权重（非自建云端）。
 * 校验 SHA-256 后写入私有目录并热更新 LocalQuantEngine 权重；失败保持旧模型。
 */
object ModelUpdater {
    private const val MANIFEST_URL =
        "https://raw.githubusercontent.com/followthelightinthedark-byte/ashare-research/main/android-app/models/manifest.json"
    private const val PREF = "alphalens_model_update"
    private val json = Json { ignoreUnknownKeys = true; isLenient = true }
    private val client = OkHttpClient.Builder().connectTimeout(8, TimeUnit.SECONDS).readTimeout(12, TimeUnit.SECONDS).build()

    private fun get(url: String): String {
        val req = Request.Builder().url(url).header("User-Agent", "AlphaLens-Android").build()
        client.newCall(req).execute().use { resp ->
            if (!resp.isSuccessful) throw IllegalStateException("HTTP ${resp.code}")
            return resp.body?.string().orEmpty()
        }
    }

    private suspend fun getAsync(url: String): String = withContext(Dispatchers.IO) { get(url) }

    private fun sha256(text: String): String =
        MessageDigest.getInstance("SHA-256").digest(text.toByteArray(Charsets.UTF_8))
            .joinToString("") { "%02x".format(it) }

    suspend fun checkAndUpdate(context: Context, force: Boolean = false): String {
        val prefs = context.getSharedPreferences(PREF, Context.MODE_PRIVATE)
        val now = System.currentTimeMillis()
        if (!force && now - prefs.getLong("last_check", 0L) < 6 * 3600_000L) return "未到检查时间"
        return try {
            val manifest = json.parseToJsonElement(getAsync(MANIFEST_URL)).jsonObject
            val model = manifest["model"]?.jsonObject ?: throw IllegalStateException("manifest missing model")
            val version = model["version"]?.jsonPrimitive?.contentOrNull.orEmpty()
            val url = model["url"]?.jsonPrimitive?.contentOrNull.orEmpty()
            val expected = model["sha256"]?.jsonPrimitive?.contentOrNull.orEmpty()
            if (version.isBlank() || url.isBlank()) throw IllegalStateException("manifest invalid")
            if (version == prefs.getString("version", null)) {
                prefs.edit().putLong("last_check", now).apply()
                return "已是最新版本 $version"
            }
            val raw = getAsync(url)
            if (expected.isNotBlank() && !sha256(raw).equals(expected, ignoreCase = true)) {
                throw IllegalStateException("sha256 mismatch")
            }
            val obj = json.parseToJsonElement(raw).jsonObject
            val weights = obj["weights"]?.jsonArray?.map { it.jsonPrimitive.doubleOrNull ?: 0.0 } ?: emptyList()
            if (weights.size != LocalQuantEngine.featureNames.size) throw IllegalStateException("feature count mismatch")
            context.filesDir.resolve("ridge_model.json").writeText(raw)
            LocalQuantEngine.setWeights(weights)
            prefs.edit().putString("version", version).putLong("last_check", now).apply()
            "已更新模型 $version"
        } catch (e: Exception) {
            prefs.edit().putLong("last_check", now).apply()
            "更新失败，继续使用本地模型：${e.message ?: "网络不可用"}"
        }
    }
}
