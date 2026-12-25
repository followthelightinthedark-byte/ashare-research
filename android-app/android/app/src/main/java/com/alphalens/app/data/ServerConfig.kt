package com.alphalens.app.data

import android.content.Context
import com.alphalens.app.BuildConfig

/**
 * 个人使用场景：在 App 内配置电脑后端地址（手机与电脑同一 Wi-Fi）。
 * 默认值为 BuildConfig.API_BASE_URL（模拟器 10.0.2.2；真机需在“我的”里改成电脑局域网 IP）。
 */
object ServerConfig {
    private const val PREF = "alphalens_server"
    private const val KEY_BASE_URL = "base_url"
    private const val KEY_TOKEN = "access_token"

    fun normalize(raw: String): String {
        var value = raw.trim()
        if (value.isEmpty()) return BuildConfig.API_BASE_URL.trimEnd('/')
        if (!value.startsWith("http://") && !value.startsWith("https://")) {
            value = "http://$value"
        }
        return value.trimEnd('/')
    }

    fun baseUrl(context: Context): String {
        val saved = context.getSharedPreferences(PREF, Context.MODE_PRIVATE).getString(KEY_BASE_URL, null)
        return normalize(saved ?: BuildConfig.API_BASE_URL)
    }

    fun setBaseUrl(context: Context, raw: String) {
        context.getSharedPreferences(PREF, Context.MODE_PRIVATE).edit()
            .putString(KEY_BASE_URL, normalize(raw))
            .apply()
    }

    fun token(context: Context): String =
        context.getSharedPreferences(PREF, Context.MODE_PRIVATE).getString(KEY_TOKEN, "demo") ?: "demo"

    fun setToken(context: Context, token: String) {
        context.getSharedPreferences(PREF, Context.MODE_PRIVATE).edit()
            .putString(KEY_TOKEN, token.trim().ifEmpty { "demo" })
            .apply()
    }
}
