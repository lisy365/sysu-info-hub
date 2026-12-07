package com.stupidtree.hitax.data.source.web.hub

import com.google.gson.annotations.SerializedName

/**
 * 云端「校园信息」接口的数据模型（sysu-info-hub，见仓库根目录 cloud/）。
 *
 * 字段名与 FastAPI 的 snake_case 响应一一对应；可空字段用 null 表示服务端未提供。
 * 这里刻意不复用 θ 社区的 Article：那套模型属于论坛（作者/点赞/评论），
 * 而 hub 的条目是「来源 + 标题 + 正文 + 已读/收藏」，两者语义不同。
 */
data class HubArticle(
    val id: Int = 0,
    @SerializedName("source_id") val sourceId: String? = null,
    @SerializedName("external_id") val externalId: String? = null,
    val title: String = "",
    val url: String? = null,
    val summary: String? = null,
    val content: String? = null,
    val category: String? = null,
    @SerializedName("published_at") val publishedAt: String? = null,
    val status: String? = null,
    @SerializedName("created_at") val createdAt: String? = null,
    @SerializedName("updated_at") val updatedAt: String? = null,
    @SerializedName("is_read") val isRead: Boolean? = null,
    @SerializedName("is_starred") val isStarred: Boolean? = null,
) {
    /** 列表/详情里显示的日期；服务端给的是带时区的 ISO 8601，取日期部分即可。 */
    val displayDate: String
        get() = listOfNotNull(publishedAt, updatedAt, createdAt)
            .firstOrNull { it.length >= 10 }
            ?.substring(0, 10)
            ?: ""

    val sourceLabel: String
        get() = sourceId ?: "未知来源"

    val categoryLabel: String
        get() = category ?: "未分类"
}

data class HubArticleList(
    val items: List<HubArticle> = emptyList(),
    val total: Int = 0,
    val limit: Int = 0,
    val offset: Int = 0,
)

data class HubSourceCount(
    @SerializedName("source_id") val sourceId: String = "",
    @SerializedName("article_count") val articleCount: Int = 0,
)

data class HubCategoryCount(
    val category: String? = null,
    @SerializedName("article_count") val articleCount: Int = 0,
)

data class HubSources(
    val sources: List<HubSourceCount> = emptyList(),
    val categories: List<HubCategoryCount> = emptyList(),
)

data class HubDeviceRequest(
    @SerializedName("device_id") val deviceId: String,
    val platform: String,
    @SerializedName("app_version") val appVersion: String,
)

data class HubDeviceToken(
    @SerializedName("access_token") val accessToken: String = "",
    @SerializedName("token_type") val tokenType: String = "bearer",
    @SerializedName("expires_in") val expiresIn: Int = 0,
    @SerializedName("device_id") val deviceId: String = "",
)

data class HubStateUpdate(
    @SerializedName("is_read") val isRead: Boolean? = null,
    @SerializedName("is_starred") val isStarred: Boolean? = null,
)

data class HubArticleState(
    @SerializedName("article_id") val articleId: Int = 0,
    @SerializedName("is_read") val isRead: Boolean = false,
    @SerializedName("is_starred") val isStarred: Boolean = false,
    @SerializedName("updated_at") val updatedAt: String? = null,
)
