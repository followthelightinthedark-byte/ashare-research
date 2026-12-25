package com.alphalens.app.data

import android.content.Context
import java.util.UUID

object PushRegistrar {
    private const val PREF = "alphalens_push"
    private const val KEY_DEVICE = "device_id"
    private const val KEY_TOKEN = "last_push_token"

    private fun prefs(context: Context) = context.getSharedPreferences(PREF, Context.MODE_PRIVATE)

    fun deviceId(context: Context): String {
        val prefs = prefs(context)
        return prefs.getString(KEY_DEVICE, null) ?: UUID.randomUUID().toString().also {
            prefs.edit().putString(KEY_DEVICE, it).apply()
        }
    }

    suspend fun register(context: Context, token: String, provider: String) {
        if (token.isBlank()) return
        AlphaLensApi.setBaseUrl(ServerConfig.baseUrl(context))
        AlphaLensApi.setAuthToken(ServerConfig.token(context))
        runCatching {
            AlphaLensApi.registerPush(deviceId(context), token, provider)
            prefs(context).edit().putString(KEY_TOKEN, token).apply()
        }
    }
}
