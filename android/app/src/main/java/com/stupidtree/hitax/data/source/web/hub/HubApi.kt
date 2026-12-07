package com.stupidtree.hitax.data.source.web.hub

import retrofit2.Call
import retrofit2.http.Body
import retrofit2.http.GET
import retrofit2.http.Header
import retrofit2.http.PATCH
import retrofit2.http.POST
import retrofit2.http.Path
import retrofit2.http.Query

/**
 * sysu-info-hub 的 Retrofit 接口。
 *
 * 与 θ 社区不同，hub 直接返回裸 JSON（没有 `{code,message,data}` 信封），
 * 错误通过 HTTP 状态码表达，所以这里统一用 `Call<T>` 自己处理响应码。
 */
interface HubApi {

    @POST("api/v1/auth/device")
    fun registerDevice(@Body body: HubDeviceRequest): Call<HubDeviceToken>

    @GET("api/v1/articles")
    fun listArticles(
        @Query("limit") limit: Int,
        @Query("offset") offset: Int,
        @Query("category") category: String?,
        @Header("Authorization") authorization: String?,
    ): Call<HubArticleList>

    @GET("api/v1/articles/{id}")
    fun getArticle(
        @Path("id") id: Int,
        @Header("Authorization") authorization: String?,
    ): Call<HubArticle>

    @PATCH("api/v1/articles/{id}/state")
    fun updateState(
        @Path("id") id: Int,
        @Header("Authorization") authorization: String,
        @Body body: HubStateUpdate,
    ): Call<HubArticleState>

    @GET("api/v1/articles/sources")
    fun getSources(): Call<HubSources>
}
