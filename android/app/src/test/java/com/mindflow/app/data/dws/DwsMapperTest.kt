package com.mindflow.app.data.dws

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class DwsMapperTest {

    @Test
    fun stableClientIdIsDeterministicAndScopedBySource() {
        val first = DwsMapper.stableClientId("msg-1")
        val second = DwsMapper.stableClientId("msg-1")
        val other = DwsMapper.stableClientId("msg-2")

        assertEquals(first, second)
        assertNotEquals(first, other)
        assertTrue(first.matches(Regex("[0-9a-f-]{36}")))
    }

    @Test
    fun messageRoundTripPreservesCoreFields() {
        val message = DwsMessage(
            externalId = "mock:cid:1",
            conversationId = "cid",
            conversationType = "group",
            conversationName = "项目群",
            senderId = "u1",
            senderName = "张三",
            messageType = "text",
            content = "hello",
            contentStatus = "readable",
            sentAt = 1_766_000_000_000L,
            attachments = listOf(Json.parseToJsonElement("""{"type":"image","name":"a.png"}""") as JsonObject),
        )

        val entity = DwsMapper.entity(message)
        val restored = DwsMapper.message(entity)

        assertEquals(message.externalId, restored.externalId)
        assertEquals(message.conversationId, restored.conversationId)
        assertEquals(message.content, restored.content)
        assertEquals(1, restored.attachments.size)
    }

    @Test
    fun ingestItemMapsDwsFieldsAndStableClientId() {
        val entity = DwsMapper.entity(
            DwsMessage(
                externalId = "msg-42",
                conversationId = "cid-42",
                conversationType = "direct",
                conversationName = "林深",
                senderName = "林深",
                content = "明天见",
                sentAt = 1_766_000_000_000L,
            )
        )

        val item = DwsMapper.ingestItem(entity)

        assertEquals("msg-42", item.external_id)
        assertEquals("cid-42", item.conversation_id)
        assertEquals("direct", item.conversation_type)
        assertEquals("林深", item.conversation_title)
        assertEquals("text", item.content_type)
        assertEquals(DwsMapper.stableClientId("msg-42"), item.client_message_id)
        assertTrue(item.received_at.startsWith("2025-"))
    }
}
