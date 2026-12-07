package com.stupidtree.hitax.data.source.web.hub

import android.content.Context
import java.util.UUID

/**
 * 设备身份与服务器地址的本地存储。
 *
 * - `device_id` 首次使用时随机生成并持久化，卸载重装会换新 id（旧设备的已读状态不会串号）；
 * - `access_token` 由 `POST /api/v1/auth/device` 换取，默认有效期一年；
 * - 服务器地址允许用户改，改地址时会清空 token（不同服务器的 token 不通用）。
 */
class HubTokenStore(context: Context) {

    private val prefs = context.applicationContext
        .getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)

    var baseUrl: String
        get() = prefs.getString(KEY_BASE_URL, null) ?: HubClient.normalizeBaseUrl(null)
        set(value) {
            prefs.edit()
                .putString(KEY_BASE_URL, HubClient.normalizeBaseUrl(value))
                .apply()
        }

    val deviceId: String
        get() {
            val existing = prefs.getString(KEY_DEVICE_ID, null)
            if (existing != null) return existing
            val generated = UUID.randomUUID().toString()
            prefs.edit().putString(KEY_DEVICE_ID, generated).apply()
            return generated
        }

    /** 有效 token；距过期不足 1 分钟视为过期，交给调用方重新注册。 */
    fun token(now: Long = System.currentTimeMillis()): String? {
        val token = prefs.getString(KEY_TOKEN, null) ?: return null
        val expiresAt = prefs.getLong(KEY_EXPIRES_AT, 0L)
        if (expiresAt <= now + 60_000L) return null
        return token
    }

    fun saveToken(token: String, expiresInSeconds: Int) {
        val expiresAt = System.currentTimeMillis() + expiresInSeconds * 1000L
        prefs.edit()
            .putString(KEY_TOKEN, token)
            .putLong(KEY_EXPIRES_AT, expiresAt)
            .apply()
    }

    fun clearToken() {
        prefs.edit()
            .remove(KEY_TOKEN)
            .remove(KEY_EXPIRES_AT)
            .apply()
    }

    companion object {
        private const val PREFS_NAME = "hub_device"
        private const val KEY_BASE_URL = "base_url"
        private const val KEY_DEVICE_ID = "device_id"
        private const val KEY_TOKEN = "access_token"
        private const val KEY_EXPIRES_AT = "access_token_expires_at"
    }
}
