package com.stupidtree.hitax.data.source.web.hub

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Test

/**
 * 可选的「契约测试」：用真实的 Retrofit 客户端打一台运行中的 hub。
 *
 * 默认跳过（junit 不联外网、CI 不启服务）。本地验证客户端 JSON 映射时：
 *
 *     # 1) 启动服务（cloud/ 下）
 *     ..\.venv\Scripts\uvicorn.exe app.main:app --port 8123 --app-dir src
 *     # 2) 跑测试
 *     cd android
 *     set HUB_E2E_BASE_URL=http://127.0.0.1:8123
 *     .\gradlew.bat :app:testDebugUnitTest --tests "*HubApiContractTest*"
 *
 * 它验证的是「客户端字段名 / 请求形状」与服务端一致，而不是业务逻辑。
 */
class HubApiContractTest {

    @Test
    fun `device token and article state round trip`() {
        val baseUrl = System.getenv("HUB_E2E_BASE_URL")
        assumeTrue(
            "set HUB_E2E_BASE_URL to a running hub to enable this test",
            !baseUrl.isNullOrBlank(),
        )
        val api = HubClient.api(baseUrl!!)
        val deviceId = "jvm-contract-" + System.currentTimeMillis()

        val tokenResponse = api.registerDevice(
            HubDeviceRequest(
                deviceId = deviceId,
                platform = "junit",
                appVersion = "test",
            ),
        ).execute()
        assertTrue(tokenResponse.code().toString(), tokenResponse.isSuccessful)
        val token = tokenResponse.body()
        assertNotNull(token)
        assertTrue(token!!.accessToken.isNotBlank())
        assertEquals(deviceId, token.deviceId)
        val authorization = "Bearer ${token.accessToken}"

        val listing = api.listArticles(50, 0, null, authorization).execute()
        assertTrue(listing.isSuccessful)
        val first = listing.body()?.items?.firstOrNull()
        assumeTrue("no article seeded on the server", first != null)

        val marked = api.updateState(
            first!!.id,
            authorization,
            HubStateUpdate(isRead = true, isStarred = false),
        ).execute()
        assertTrue(marked.isSuccessful)
        assertEquals(true, marked.body()?.isRead)

        val detail = api.getArticle(first.id, authorization).execute()
        assertTrue(detail.isSuccessful)
        assertEquals(true, detail.body()?.isRead)

        val sources = api.getSources().execute()
        assertTrue(sources.isSuccessful)
        assertNotNull(sources.body()?.sources)
    }
}
