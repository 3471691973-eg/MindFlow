package com.mindflow.app.data.remote

import com.mindflow.app.data.dws.DwsConversation
import com.mindflow.app.data.remote.dto.AuthorizationActionRequest
import com.mindflow.app.data.remote.dto.AuthorizationUpdateRequest
import com.mindflow.app.data.remote.dto.ConversationAuthorizationDto
import com.mindflow.app.data.remote.dto.ConversationSyncItem
import com.mindflow.app.data.remote.dto.ConversationSyncRequest
import com.mindflow.app.util.DwsAuthorizationFormat
import kotlinx.serialization.json.Json
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class AuthorizationFormatTest {

    private val json = Json {
        ignoreUnknownKeys = true
        encodeDefaults = true
        explicitNulls = false
    }

    private fun conversation(
        status: String = "unauthorized",
        available: Boolean = true,
        collection: Boolean = false,
        upload: Boolean = false,
        ai: Boolean = false,
        lastSync: String = "never",
    ) = DwsConversation(
        id = "cid-1",
        name = "测试群",
        authStatus = status,
        isAvailable = available,
        collectionEnabled = collection,
        uploadEnabled = upload,
        aiAnalysisEnabled = ai,
        lastSyncStatus = lastSync,
    )

    @Test
    fun `permission matrix requires collection upload ai chain`() {
        assertFalse(DwsAuthorizationFormat.canCollect(conversation()))
        assertFalse(DwsAuthorizationFormat.canUpload(conversation()))
        assertFalse(DwsAuthorizationFormat.canAnalyze(conversation()))

        val collectionOnly = conversation(
            status = "authorized", collection = true, upload = true, ai = false
        )
        assertTrue(DwsAuthorizationFormat.canCollect(collectionOnly))
        assertTrue(DwsAuthorizationFormat.canUpload(collectionOnly))
        assertFalse(DwsAuthorizationFormat.canAnalyze(collectionOnly))

        val full = conversation(
            status = "authorized", collection = true, upload = true, ai = true
        )
        assertTrue(DwsAuthorizationFormat.canAnalyze(full))

        // Invalid combinations must never grant higher-layer permission.
        val bad = conversation(status = "authorized", collection = false, upload = true, ai = true)
        assertFalse(DwsAuthorizationFormat.canCollect(bad))
        assertFalse(DwsAuthorizationFormat.canUpload(bad))
        assertFalse(DwsAuthorizationFormat.canAnalyze(bad))

        for (status in listOf("unauthorized", "paused", "revoked")) {
            val c = conversation(status = status, collection = true, upload = true, ai = true)
            assertFalse(DwsAuthorizationFormat.canCollect(c))
            assertFalse(DwsAuthorizationFormat.canUpload(c))
            assertFalse(DwsAuthorizationFormat.canAnalyze(c))
        }
        val unavailable = conversation(
            status = "authorized", available = false, collection = true, upload = true, ai = true
        )
        assertFalse(DwsAuthorizationFormat.canAnalyze(unavailable))
        assertEquals("unavailable", DwsAuthorizationFormat.effectiveStatus("authorized", false))
    }

    @Test
    fun `status and sync labels distinguish authorization and sync state`() {
        assertEquals("未授权", DwsAuthorizationFormat.statusLabel(conversation()))
        assertEquals(
            "尚未授权",
            DwsAuthorizationFormat.syncStateLabel(conversation())
        )
        val authorizedNever = conversation(status = "authorized", collection = true)
        assertEquals("已授权", DwsAuthorizationFormat.statusLabel(authorizedNever))
        assertEquals("已授权但尚未同步", DwsAuthorizationFormat.syncStateLabel(authorizedNever))
        assertEquals(
            "正在同步",
            DwsAuthorizationFormat.syncStateLabel(authorizedNever, syncing = true)
        )
        assertEquals(
            "同步成功",
            DwsAuthorizationFormat.syncStateLabel(authorizedNever.copy(lastSyncStatus = "succeeded"))
        )
        assertEquals(
            "同步失败",
            DwsAuthorizationFormat.syncStateLabel(authorizedNever.copy(lastSyncStatus = "failed"))
        )
        val revoked = conversation(status = "revoked", collection = true)
        assertEquals("已撤销", DwsAuthorizationFormat.statusLabel(revoked))
        assertTrue(DwsAuthorizationFormat.syncStateLabel(revoked).startsWith("已撤销"))
        assertEquals("已暂停", DwsAuthorizationFormat.syncStateLabel(conversation(status = "paused")))
        assertEquals(
            "会话不可用",
            DwsAuthorizationFormat.syncStateLabel(conversation(available = false))
        )
        assertEquals("未开启上传权限", DwsAuthorizationFormat.permissionDeniedReason(
            conversation(status = "authorized", collection = true, upload = false)
        ))
        assertNull(DwsAuthorizationFormat.permissionDeniedReason(
            conversation(status = "authorized", collection = true, upload = true, ai = true)
        ))
    }

    @Test
    fun `authorization dto and request serialization match backend contract`() {
        val payload = """
            {
              "id": 12,
              "source": "dingtalk",
              "conversation_id": "cid-1",
              "conversation_name": "项目群",
              "conversation_type": "group",
              "status": "authorized",
              "authorization_status": "authorized",
              "is_available": true,
              "collection_enabled": true,
              "upload_enabled": true,
              "ai_analysis_enabled": false,
              "effective_collection": true,
              "effective_upload": true,
              "effective_ai_analysis": false,
              "last_sync_status": "succeeded"
            }
        """.trimIndent()
        val dto = json.decodeFromString(ConversationAuthorizationDto.serializer(), payload)
        assertEquals(12L, dto.id)
        assertEquals("cid-1", dto.conversation_id)
        assertTrue(dto.collection_enabled)
        assertFalse(dto.ai_analysis_enabled)
        assertEquals("succeeded", dto.last_sync_status)

        val sync = json.encodeToString(
            ConversationSyncRequest.serializer(),
            ConversationSyncRequest(
                source = "dingtalk",
                conversations = listOf(
                    ConversationSyncItem(conversation_id = "cid-1", name = "项目群", type = "group")
                ),
                complete = true,
            ),
        )
        assertTrue(sync.contains("cid-1"))
        assertTrue(sync.contains("\"complete\":true"))

        val update = json.encodeToString(
            AuthorizationUpdateRequest.serializer(),
            AuthorizationUpdateRequest(collection_enabled = true, upload_enabled = false, reason = "test"),
        )
        assertTrue(update.contains("\"collection_enabled\":true"))
        assertTrue(update.contains("\"reason\":\"test\""))
        val action = json.encodeToString(
            AuthorizationActionRequest.serializer(),
            AuthorizationActionRequest(reason = "确认"),
        )
        assertTrue(action.contains("\"reason\":\"确认\""))
    }
}
