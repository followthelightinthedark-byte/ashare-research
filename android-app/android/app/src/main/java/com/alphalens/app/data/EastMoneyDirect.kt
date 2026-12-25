package com.alphalens.app.data

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.OkHttpClient
import okhttp3.Request
import java.io.IOException
import java.util.concurrent.TimeUnit
import kotlin.math.max
import kotlin.math.min

/**
 * 单机版直连东方财富公开接口（手机联网直连，无后端）。
 * 仅用于个人学习研究；公开接口无 SLA。
 */
object EastMoneyDirect {
    private const val CLIST = "https://push2.eastmoney.com/api/qt/clist/get"
    private const val ULIST = "https://push2.eastmoney.com/api/qt/ulist.np/get"
    private const val KLINE = "https://push2his.eastmoney.com/api/qt/stock/kline/get"
    private const val FS_ALL = "m:0+t:6,m:0+t:80,m:1+t:2,m:1+t:23,m:0+t:81+s:2048"
    private const val UA = "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/124.0 Mobile Safari/537.36"

    private val json = Json { ignoreUnknownKeys = true; isLenient = true }
    private val client = OkHttpClient.Builder()
        .connectTimeout(8, TimeUnit.SECONDS)
        .readTimeout(15, TimeUnit.SECONDS)
        .build()

    private fun getJson(base: String, params: Map<String, String>): JsonObject {
        val b = base.toHttpUrl().newBuilder()
        params.forEach { (k, v) -> b.addQueryParameter(k, v) }
        val req = Request.Builder().url(b.build()).header("User-Agent", UA).header("Referer", "https://quote.eastmoney.com/").build()
        client.newCall(req).execute().use { resp ->
            if (!resp.isSuccessful) throw IOException("HTTP ${resp.code}")
            val raw = resp.body?.string().orEmpty()
            return json.parseToJsonElement(raw).jsonObject
        }
    }

    private fun JsonObject.str(key: String): String? {
        val e = this[key]
        return if (e == null || e is JsonNull) null else e.jsonPrimitive.contentOrNull
    }

    private fun JsonObject.dbl(key: String): Double? {
        val e = this[key]
        return if (e == null || e is JsonNull) null else e.jsonPrimitive.doubleOrNull
    }

    private fun JsonObject.int(key: String): Int? {
        val e = this[key]
        return if (e == null || e is JsonNull) null else e.jsonPrimitive.intOrNull
    }

    private fun boardOf(code: String): String = when {
        code.startsWith("688") || code.startsWith("689") -> "科创板"
        code.startsWith("6") -> "沪主板"
        code.startsWith("300") || code.startsWith("301") -> "创业板"
        code.startsWith("920") || code.startsWith("8") || code.startsWith("4") -> "北交所"
        else -> "深主板"
    }

    private fun limitPct(board: String, isSt: Boolean): Double = when {
        isSt && (board == "沪主板" || board == "深主板") -> 5.0
        board == "科创板" || board == "创业板" -> 20.0
        board == "北交所" -> 30.0
        else -> 10.0
    }

    private fun snapshotFromRow(o: JsonObject, code: String, name: String): StockSnapshot {
        val board = boardOf(code)
        val isSt = name.contains("ST", ignoreCase = true) || name.contains("退")
        val price = o.dbl("f2") ?: 0.0
        val pct = o.dbl("f3") ?: 0.0
        val prevClose = if (price > 0 && pct != -100.0) price / (1.0 + pct / 100.0) else 0.0
        val lim = limitPct(board, isSt)
        return StockSnapshot(
            code = code,
            name = name,
            board = board,
            price = price,
            pctChg = pct,
            open = o.dbl("f17") ?: 0.0,
            high = o.dbl("f15") ?: 0.0,
            low = o.dbl("f16") ?: 0.0,
            prevClose = prevClose,
            volume = o.dbl("f5") ?: 0.0,
            amount = o.dbl("f6") ?: 0.0,
            turnover = o.dbl("f8") ?: 0.0,
            volumeRatio = o.dbl("f10") ?: 0.0,
            change = o.dbl("f4") ?: 0.0,
            amplitude = o.dbl("f7") ?: 0.0,
            peDynamic = o.dbl("f9"),
            pb = o.dbl("f23"),
            totalMcap = o.dbl("f20"),
            floatMcap = o.dbl("f21"),
            pctChg60d = o.dbl("f24"),
            pctChgYtd = o.dbl("f25"),
            industry = o.str("f100").orEmpty(),
            limitUpPrice = if (prevClose > 0) prevClose * (1 + lim / 100.0) else 0.0,
            limitDownPrice = if (prevClose > 0) prevClose * (1 - lim / 100.0) else 0.0,
            isSuspended = price <= 0.0,
            isST = isSt,
            asOf = "",
            source = "EASTMONEY_PUBLIC",
            stale = false,
        )
    }

    /** 全 A 快照：按 100 条/页分页抓取；失败时抛出由上层回退缓存。 */
    fun fetchAllSnapshots(maxPages: Int = 80): List<StockSnapshot> {
        val out = ArrayList<StockSnapshot>(6000)
        var page = 1
        var total = Int.MAX_VALUE
        while (page <= maxPages && out.size < total) {
            val obj = getJson(
                CLIST,
                mapOf(
                    "pn" to page.toString(), "pz" to "100", "po" to "1", "np" to "1",
                    "fltt" to "2", "invt" to "2", "fid" to "f12", "fs" to FS_ALL,
                    "fields" to "f2,f3,f4,f5,f6,f7,f8,f9,f10,f12,f13,f14,f15,f16,f17,f18,f20,f21,f23,f24,f25,f100",
                ),
            )
            val data = obj["data"]?.jsonObject ?: break
            total = data["total"]?.jsonPrimitive?.intOrNull ?: 0
            val diff: JsonArray = data["diff"]?.jsonArray ?: break
            if (diff.isEmpty()) break
            for (el in diff) {
                val o = el.jsonObject
                val code = o.str("f12")?.padStart(6, '0') ?: continue
                val name = o.str("f14").orEmpty()
                out.add(snapshotFromRow(o, code, name))
            }
            page++
        }
        if (out.isEmpty()) throw IOException("empty universe")
        return out
    }

    fun fetchSnapshots(codes: List<String>): List<StockSnapshot> {
        if (codes.isEmpty()) return emptyList()
        val secids = codes.joinToString(",") { code ->
            val c = code.padStart(6, '0')
            if (c.startsWith("6")) "1.$c" else "0.$c"
        }
        val obj = getJson(
            ULIST,
            mapOf(
                "secids" to secids,
                "fields" to "f2,f3,f4,f5,f6,f7,f8,f9,f10,f12,f13,f14,f15,f16,f17,f18,f20,f21,f23,f24,f25,f100",
            ),
        )
        val diff = obj["data"]?.jsonObject?.get("diff")?.jsonArray ?: return emptyList()
        return diff.mapNotNull { el ->
            val o = el.jsonObject
            val code = o.str("f12")?.padStart(6, '0') ?: return@mapNotNull null
            snapshotFromRow(o, code, o.str("f14").orEmpty())
        }
    }

    fun fetchIndices(): List<IndexQuote> {
        val obj = getJson(
            ULIST,
            mapOf("secids" to "1.000001,0.399001,0.399006,1.000688,0.899050", "fields" to "f2,f3,f6,f12,f14,f20"),
        )
        val diff = obj["data"]?.jsonObject?.get("diff")?.jsonArray ?: return emptyList()
        return diff.map { el ->
            val o = el.jsonObject
            IndexQuote(
                code = o.str("f12").orEmpty(),
                name = o.str("f14").orEmpty(),
                price = (o.dbl("f2") ?: 0.0) / 100.0,
                pctChg = (o.dbl("f3") ?: 0.0) / 100.0,
                turnover = o.dbl("f6") ?: 0.0,
                asOf = "",
                stale = false,
            )
        }
    }

    fun fetchDaily(code: String, limit: Int = 120): List<Bar> {
        val c = code.padStart(6, '0')
        val secid = if (c.startsWith("6")) "1.$c" else "0.$c"
        val obj = getJson(
            KLINE,
            mapOf(
                "secid" to secid, "klt" to "101", "fqt" to "1", "beg" to "0", "end" to "20500101",
                "lmt" to max(5, min(limit, 500)).toString(),
                "fields1" to "f1,f2,f3,f4,f5,f6",
                "fields2" to "f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61",
            ),
        )
        val klines = obj["data"]?.jsonObject?.get("klines")?.jsonArray ?: return emptyList()
        return klines.mapNotNull { el ->
            val parts = el.jsonPrimitive.contentOrNull?.split(",") ?: return@mapNotNull null
            if (parts.size < 7) return@mapNotNull null
            val open = parts[1].toDoubleOrNull() ?: return@mapNotNull null
            val close = parts[2].toDoubleOrNull() ?: return@mapNotNull null
            val high = parts[3].toDoubleOrNull() ?: return@mapNotNull null
            val low = parts[4].toDoubleOrNull() ?: return@mapNotNull null
            val volume = parts[5].toDoubleOrNull() ?: 0.0
            val amount = parts[6].toDoubleOrNull() ?: 0.0
            Bar(
                time = parts[0] + "T15:00:00+08:00",
                open = open, high = high, low = low, close = close,
                volume = volume, amount = amount, avgPrice = (open + close) / 2.0,
            )
        }
    }
}
