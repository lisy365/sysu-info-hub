package com.stupidtree.hitax.data.source.web.hub

import com.google.gson.Gson
import com.stupidtree.hitax.BuildConfig
import okhttp3.OkHttpClient
import retrofit2.Retrofit
import retrofit2.converter.gson.GsonConverterFactory
import java.util.concurrent.TimeUnit

/**
 * hub 的 Retrofit 客户端。baseUrl 可被用户在「校园信息 → 服务器地址」里改，
 * 因此这里按 baseUrl 缓存实例，改地址后自动重建。
 */
object HubClient {

    private const val TIMEOUT_SECONDS = 15L

    private val gson = Gson()

    private val httpClient: OkHttpClient by lazy {
        OkHttpClient.Builder()
            .connectTimeout(TIMEOUT_SECONDS, TimeUnit.SECONDS)
            .readTimeout(TIMEOUT_SECONDS, TimeUnit.SECONDS)
            .writeTimeout(TIMEOUT_SECONDS, TimeUnit.SECONDS)
            .build()
    }

    private var cachedBaseUrl: String? = null
    private var cachedApi: HubApi? = null

    fun api(baseUrl: String): HubApi {
        val normalized = normalizeBaseUrl(baseUrl)
        synchronized(this) {
            val cached = cachedApi
            if (cached != null && normalized == cachedBaseUrl) return cached
            val api = Retrofit.Builder()
                .baseUrl(normalized)
                .client(httpClient)
                .addConverterFactory(GsonConverterFactory.create(gson))
                .build()
                .create(HubApi::class.java)
            cachedBaseUrl = normalized
            cachedApi = api
            return api
        }
    }

    /** 补全协议与结尾斜杠，空值回落到编译期默认地址。 */
    fun normalizeBaseUrl(raw: String?): String {
        var url = raw?.trim().orEmpty()
        if (url.isEmpty()) url = BuildConfig.HUB_BASE_URL
        if (!url.startsWith("http://", ignoreCase = true) &&
            !url.startsWith("https://", ignoreCase = true)
        ) {
            url = "http://$url"
        }
        if (!url.endsWith("/")) url = "$url/"
        return url
    }
}
