package com.alphalens.app.data

import android.content.Context

/** 首次启动风险揭示/隐私政策确认状态（本地）。 */
object ConsentStore {
    private const val PREF = "alphalens_consent"
    private const val KEY_ACCEPTED = "accepted_v1"

    fun hasConsent(context: Context): Boolean =
        context.getSharedPreferences(PREF, Context.MODE_PRIVATE).getBoolean(KEY_ACCEPTED, false)

    fun accept(context: Context) {
        context.getSharedPreferences(PREF, Context.MODE_PRIVATE).edit().putBoolean(KEY_ACCEPTED, true).apply()
    }
}
