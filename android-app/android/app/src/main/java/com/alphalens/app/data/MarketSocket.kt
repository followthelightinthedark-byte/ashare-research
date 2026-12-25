package com.alphalens.app.data

import android.os.Handler
import android.os.Looper
import com.alphalens.app.BuildConfig
import kotlinx.serialization.decodeFromString
import kotlinx.serialization.json.Json
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import java.util.concurrent.TimeUnit

/**
 * MVP 实时流：WebSocket（/v1/stream），失败后 3 秒退避重连。
 * 与 SSE（MarketStream）保持相同的 onTick/onState 回调，便于灰度切换。
 */
class MarketSocket(
    private val onTick: (StreamTick) -> Unit,
    private val onState: (String) -> Unit = {},
) {
    private val main = Handler(Looper.getMainLooper())
    private val json = Json { ignoreUnknownKeys = true; isLenient = true }
    private val client = OkHttpClient.Builder()
        .connectTimeout(4, TimeUnit.SECONDS)
        .readTimeout(0, TimeUnit.MILLISECONDS)
        .build()
    private var socket: WebSocket? = null
    private var closed = false

    private val retry = Runnable { if (!closed) connect() }

    fun start() {
        closed = false
        connect()
    }

    fun stop() {
        closed = true
        main.removeCallbacks(retry)
        socket?.close(1000, "client stop")
        socket = null
    }

    private fun connect() {
        val httpBase = BuildConfig.API_BASE_URL.trimEnd('/')
        val wsBase = when {
            httpBase.startsWith("https://") -> "wss://" + httpBase.removePrefix("https://")
            httpBase.startsWith("http://") -> "ws://" + httpBase.removePrefix("http://")
            else -> httpBase
        }
        val request = Request.Builder().url(wsBase + "/v1/stream").build()
        socket = client.newWebSocket(
            request,
            object : WebSocketListener() {
                override fun onOpen(webSocket: WebSocket, response: Response) {
                    main.post { if (!closed) onState("connected") }
                }

                override fun onMessage(webSocket: WebSocket, text: String) {
                    val tick = runCatching { json.decodeFromString<StreamTick>(text) }.getOrNull() ?: return
                    main.post { if (!closed) onTick(tick) }
                }

                override fun onClosing(webSocket: WebSocket, code: Int, reason: String) {
                    webSocket.close(1000, null)
                    scheduleRetry()
                }

                override fun onClosed(webSocket: WebSocket, code: Int, reason: String) {
                    scheduleRetry()
                }

                override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) {
                    scheduleRetry()
                }
            },
        )
    }

    private fun scheduleRetry() {
        main.post {
            if (!closed) {
                onState("reconnecting")
                main.removeCallbacks(retry)
                main.postDelayed(retry, 3000)
            }
        }
    }
}
