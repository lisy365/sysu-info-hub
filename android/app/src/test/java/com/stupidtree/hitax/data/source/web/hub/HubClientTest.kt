package com.stupidtree.hitax.data.source.web.hub

import org.junit.Assert.assertEquals
import org.junit.Test

/**
 * hub 客户端里的纯逻辑单测（不依赖 Android 运行时）。
 *
 * 覆盖两处最容易在重构中改坏的规则：服务器地址规整、列表日期回退顺序。
 */
class HubClientTest {

    @Test
    fun `adds http scheme and trailing slash`() {
        assertEquals(
            "http://hub.example.com/",
            HubClient.normalizeBaseUrl("hub.example.com"),
        )
    }

    @Test
    fun `keeps https and does not duplicate the slash`() {
        assertEquals(
            "https://hub.example.com/",
            HubClient.normalizeBaseUrl("https://hub.example.com/"),
        )
    }

    @Test
    fun `trims whitespace and rejects blank input by falling back to the build default`() {
        assertEquals(
            HubClient.normalizeBaseUrl(com.stupidtree.hitax.BuildConfig.HUB_BASE_URL),
            HubClient.normalizeBaseUrl("   "),
        )
    }

    @Test
    fun `display date prefers published then updated then created`() {
        assertEquals(
            "2026-12-01",
            HubArticle(
                publishedAt = "2026-12-01T08:00:00+08:00",
                updatedAt = "2026-12-02T08:00:00+08:00",
                createdAt = "2026-12-03T08:00:00+08:00",
            ).displayDate,
        )
        assertEquals(
            "2026-12-02",
            HubArticle(
                publishedAt = null,
                updatedAt = "2026-12-02T08:00:00+08:00",
                createdAt = "2026-12-03T08:00:00+08:00",
            ).displayDate,
        )
        assertEquals("", HubArticle().displayDate)
    }

    @Test
    fun `source and category labels fall back to readable placeholders`() {
        val article = HubArticle(sourceId = null, category = null)
        assertEquals("未知来源", article.sourceLabel)
        assertEquals("未分类", article.categoryLabel)
    }
}
