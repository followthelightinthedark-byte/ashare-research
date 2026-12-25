package com.alphalens.app.data

import android.os.Handler
import android.os.Looper
import com.alphalens.app.BuildConfig
import kotlinx.serialization.decodeFromString
import kotlinx.serialization.json.Json
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import okhttp3.sse.EventSource
import okhttp3.sse.EventSourceListener
import okhttp3.sse.EventSources
import java.util.concurrent.TimeUnit

/**
 * MVP 实时流：SSE（/v1/stream/sse），失败后 3 秒退避重连。
 * 生产版可替换为 WebSocket 网关，对上层只暴露 start/stop 与回调。
 */
class MarketStream(
    private val onTick: (StreamTick) -> Unit,
    private val onState: (String) -> Unit = {},
) {
    private val main = Handler(Looper.getMainLooper())
    private val json = Json { ignoreUnknownKeys = true; isLenient = true }
    private val client = OkHttpClient.Builder()
        .connectTimeout(4, TimeUnit.SECONDS)
        .readTimeout(0, TimeUnit.MILLISECONDS)
        .build()
    private var source: EventSource? = null
    private var closed = false

    private val retry = Runnable {
        if (!closed) connect()
    }

    fun start() {
        closed = false
        connect()
    }

    fun stop() {
        closed = true
        main.removeCallbacks(retry)
        source?.cancel()
        source = null
    }

    private fun connect() {
        source?.cancel()
        val request = Request.Builder()
            .url(BuildConfig.API_BASE_URL.trimEnd('/') + "/v1/stream/sse")
            .header("Accept", "text/event-stream")
            .header("Authorization", "Bearer demo")
            .build()
        source = EventSources.createFactory(client).newEventSource(
            request,
            object : EventSourceListener() {
                override fun onOpen(eventSource: EventSource, response: Response) {
                    main.post { if (!closed) onState("connected") }
                }

                override fun onEvent(eventSource: EventSource, id: String?, type: String?, data: String) {
                    val tick = runCatching { json.decodeFromString<StreamTick>(data) }.getOrNull() ?: return
                    main.post { if (!closed) onTick(tick) }
                }

                override fun onClosed(eventSource: EventSource) {
                    main.post {
                        if (!closed) {
                            onState("reconnecting")
                            main.removeCallbacks(retry)
                            main.postDelayed(retry, 3000)
                        }
                    }
                }

                override fun onFailure(eventSource: EventSource, t: Throwable?, response: Response?) {
                    main.post {
                        if (!closed) {
                            onState("reconnecting")
                            main.removeCallbacks(retry)
                            main.postDelayed(retry, 3000)
                        }
                    }
                }
            },
        )
    }
}
