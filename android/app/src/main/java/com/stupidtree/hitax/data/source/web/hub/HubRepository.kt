package com.stupidtree.hitax.data.source.web.hub

import android.content.Context
import retrofit2.Call
import retrofit2.Callback
import retrofit2.Response
import java.io.IOException

/**
 * 「校园信息」的仓库层：负责设备令牌的获取/续期、把网络错误翻译成可直接展示的文案。
 *
 * 所有回调都在主线程（Retrofit 在 Android 上默认把回调 post 到主线程），
 * ViewModel 可以直接更新 LiveData。
 */
class HubRepository private constructor(context: Context) {

    private val appContext = context.applicationContext
    private val store = HubTokenStore(appContext)

    val baseUrl: String
        get() = store.baseUrl

    val deviceId: String
        get() = store.deviceId

    fun setBaseUrl(raw: String) {
        val normalized = HubClient.normalizeBaseUrl(raw)
        if (normalized == store.baseUrl) return
        store.baseUrl = normalized
        // 换了服务器，旧 token 不再通用。
        store.clearToken()
    }

    fun isDefaultServer(): Boolean =
        store.baseUrl == HubClient.normalizeBaseUrl(null)

    /** 分类筛选菜单；失败不算致命，返回空列表即可。 */
    fun loadCategories(onResult: (List<String>?, String?) -> Unit) {
        HubClient.api(store.baseUrl).getSources().enqueue(
            object : Callback<HubSources> {
                override fun onResponse(
                    call: Call<HubSources>,
                    response: Response<HubSources>,
                ) {
                    if (!response.isSuccessful) {
                        onResult(null, httpMessage(response.code()))
                        return
                    }
                    val categories = response.body()?.categories
                        ?.mapNotNull { it.category }
                        ?.distinct()
                        ?: emptyList()
                    onResult(categories, null)
                }

                override fun onFailure(call: Call<HubSources>, t: Throwable) {
                    onResult(null, networkMessage(t))
                }
            },
        )
    }

    fun loadArticles(
        category: String?,
        offset: Int,
        limit: Int,
        onResult: (HubArticleList?, String?) -> Unit,
    ) {
        authed({ token ->
            HubClient.api(store.baseUrl)
                .listArticles(limit, offset, category, token)
        }, onResult)
    }

    fun loadArticle(id: Int, onResult: (HubArticle?, String?) -> Unit) {
        authed({ token ->
            HubClient.api(store.baseUrl).getArticle(id, token)
        }, onResult)
    }

    fun updateState(
        id: Int,
        isRead: Boolean?,
        isStarred: Boolean?,
        onResult: (HubArticleState?, String?) -> Unit,
    ) {
        authed({ token ->
            HubClient.api(store.baseUrl)
                .updateState(id, token, HubStateUpdate(isRead, isStarred))
        }, onResult)
    }

    /**
     * 带设备令牌执行请求：没有令牌先注册；401 时清空令牌重注册并重试一次。
     *
     * `build` 每次都会新建一个 Call —— Retrofit 的 Call 不能重复入队，
     * 重试必须重新构造。
     */
    private fun <T> authed(
        build: (String) -> Call<T>,
        onResult: (T?, String?) -> Unit,
        attempt: Int = 0,
    ) {
        ensureToken { token, error ->
            if (token == null) {
                onResult(null, error)
                return@ensureToken
            }
            build("Bearer $token").enqueue(object : Callback<T> {
                override fun onResponse(call: Call<T>, response: Response<T>) {
                    if (response.isSuccessful) {
                        onResult(response.body(), null)
                        return
                    }
                    if (response.code() == 401 && attempt == 0) {
                        store.clearToken()
                        authed(build, onResult, attempt + 1)
                        return
                    }
                    onResult(null, httpMessage(response.code()))
                }

                override fun onFailure(call: Call<T>, t: Throwable) {
                    onResult(null, networkMessage(t))
                }
            })
        }
    }

    private fun ensureToken(onReady: (String?, String?) -> Unit) {
        val existing = store.token()
        if (existing != null) {
            onReady(existing, null)
            return
        }
        registerDevice { ok, error ->
            if (!ok) {
                onReady(null, error ?: "无法注册设备令牌")
                return@registerDevice
            }
            onReady(store.token(), null)
        }
    }

    private fun registerDevice(onResult: (Boolean, String?) -> Unit) {
        val request = HubDeviceRequest(
            deviceId = store.deviceId,
            platform = "android",
            appVersion = appVersion(),
        )
        HubClient.api(store.baseUrl).registerDevice(request).enqueue(
            object : Callback<HubDeviceToken> {
                override fun onResponse(
                    call: Call<HubDeviceToken>,
                    response: Response<HubDeviceToken>,
                ) {
                    val body = response.body()
                    if (!response.isSuccessful || body == null ||
                        body.accessToken.isBlank()
                    ) {
                        // A 404 here almost always means the server predates the
                        // device-token endpoint; say so instead of "内容不存在".
                        val message = if (response.code() == 404) {
                            "服务器未部署设备令牌接口（404）"
                        } else {
                            httpMessage(response.code())
                        }
                        onResult(false, message)
                        return
                    }
                    store.saveToken(
                        body.accessToken,
                        body.expiresIn.coerceIn(3600, 5_256_000),
                    )
                    onResult(true, null)
                }

                override fun onFailure(call: Call<HubDeviceToken>, t: Throwable) {
                    onResult(false, networkMessage(t))
                }
            },
        )
    }

    private fun appVersion(): String = try {
        appContext.packageManager
            .getPackageInfo(appContext.packageName, 0)
            .versionName ?: "unknown"
    } catch (e: Exception) {
        "unknown"
    }

    private fun httpMessage(code: Int): String = when {
        code == 401 -> "设备令牌已失效，正在重新注册"
        code == 404 -> "内容不存在或已被移除"
        code in 500..599 -> "云端服务暂时不可用（$code）"
        else -> "请求失败（$code）"
    }

    private fun networkMessage(t: Throwable): String = when (t) {
        is IOException -> "网络不可用，请检查网络或服务器地址"
        else -> "请求出错：${t.javaClass.simpleName}"
    }

    companion object {
        @Volatile
        private var instance: HubRepository? = null

        fun getInstance(context: Context): HubRepository =
            instance ?: synchronized(this) {
                instance ?: HubRepository(context).also { instance = it }
            }
    }
}
