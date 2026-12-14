package com.mindflow.app.data.remote

import com.mindflow.app.data.model.MemoryCategory
import com.mindflow.app.data.remote.dto.AuthResponse
import com.mindflow.app.data.remote.dto.ChatResponse
import com.mindflow.app.data.remote.dto.ErrorEnvelope
import com.mindflow.app.data.remote.dto.MemoryEntryDto
import com.mindflow.app.data.remote.dto.Page
import kotlinx.serialization.json.Json
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * 校验 Android DTO 能与后端契约（docs/api/API_CONVENTIONS.md）对齐。
 * 这些测试只依赖 JVM，不需要 Android 设备或后端。
 */
class DtoSerializationTest {

    private val json = Json {
        ignoreUnknownKeys = true
        explicitNulls = false
    }

    @Test
    fun `auth response parses user and tokens`() {
        val payload = """
            {
              "user": {
                "id": 7,
                "username": "alice",
                "email": null,
                "display_name": "Alice",
                "timezone": "Asia/Shanghai",
                "created_at": "2026-12-11T09:31:00Z"
              },
              "access": "access-token",
              "refresh": "refresh-token",
              "token_type": "Bearer",
              "expires_in": 1800
            }
        """.trimIndent()

        val response = json.decodeFromString(AuthResponse.serializer(), payload)

        assertEquals(7L, response.user.id)
        assertEquals("Alice", response.user.display_name)
        assertEquals("access-token", response.access)
        assertEquals(1800L, response.expires_in)
    }

    @Test
    fun `paginated memory entries parse`() {
        val payload = """
            {
              "count": 1,
              "next": null,
              "previous": null,
              "results": [
                {
                  "id": 12,
                  "category": "preference",
                  "text": "喜欢小步提交",
                  "keywords": ["提交", "偏好"],
                  "importance": 7,
                  "confidence": 0.9,
                  "status": "active",
                  "source_type": "user_stated",
                  "evidence": "",
                  "never_mention": false,
                  "expires_at": null,
                  "created_at": "2026-12-11T09:31:00Z",
                  "updated_at": "2026-12-11T09:31:00Z"
                }
              ]
            }
        """.trimIndent()

        val page = json.decodeFromString(Page.serializer(MemoryEntryDto.serializer()), payload)

        assertEquals(1, page.count)
        assertEquals(12L, page.results.single().id)
        assertEquals(listOf("提交", "偏好"), page.results.single().keywords)
    }

    @Test
    fun `chat response allows null assistant message`() {
        val payload = """
            {
              "user_message": {
                "id": 1,
                "role": "user",
                "content": "你好",
                "status": "completed",
                "created_at": "2026-12-11T09:31:00Z"
              },
              "assistant_message": null,
              "conversation": {
                "id": 3,
                "title": "新对话",
                "model": "deepseek-chat",
                "status": "active",
                "last_message_at": null,
                "created_at": "2026-12-11T09:31:00Z",
                "updated_at": "2026-12-11T09:31:00Z"
              }
            }
        """.trimIndent()

        val response = json.decodeFromString(ChatResponse.serializer(), payload)

        assertEquals(1L, response.user_message.id)
        assertNull(response.assistant_message)
        assertEquals(3L, response.conversation.id)
    }

    @Test
    fun `error envelope parses field details`() {
        val payload = """
            {
              "error": {
                "code": "VALIDATION_ERROR",
                "message": "请求参数不合法",
                "details": {"password": ["密码至少 8 个字符"]},
                "request_id": "req_test"
              }
            }
        """.trimIndent()

        val envelope = json.decodeFromString(ErrorEnvelope.serializer(), payload)

        assertEquals("VALIDATION_ERROR", envelope.error?.code)
        assertTrue(envelope.error?.details.toString().contains("密码至少 8 个字符"))
    }

    @Test
    fun `unknown memory category falls back without crashing`() {
        assertEquals(MemoryCategory.PROJECT, MemoryCategory.fromWire("not-a-category"))
        assertEquals(MemoryCategory.PREFERENCE, MemoryCategory.fromWire("preference"))
    }
}
