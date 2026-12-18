package com.mindflow.app.data.dws

import com.mindflow.app.data.local.DwsConversationEntity
import com.mindflow.app.data.local.DwsMessageEntity
import com.mindflow.app.data.remote.dto.MessageIngestItem
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import java.time.Instant
import java.util.UUID

/** Pure DWS mapping helpers, kept testable without Android/Room. */
object DwsMapper {
    const val SOURCE = "dingtalk"

    private val json = Json { ignoreUnknownKeys = true }

    fun conversation(entity: DwsConversationEntity): DwsConversation = DwsConversation(
        id = entity.id,
        name = entity.name,
        type = entity.type,
        enabled = entity.enabled,
        lastSyncAt = entity.lastSyncAt,
        lastMessageAt = entity.lastMessageAt,
        unreadCount = entity.unreadCount,
        authorizationId = entity.authorizationId,
        authStatus = entity.authStatus,
        isAvailable = entity.isAvailable,
        collectionEnabled = entity.collectionEnabled,
        uploadEnabled = entity.uploadEnabled,
        aiAnalysisEnabled = entity.aiAnalysisEnabled,
        lastSyncStatus = entity.lastSyncStatus,
        lastSyncError = entity.lastSyncError,
    )

    fun message(entity: DwsMessageEntity): DwsMessage = DwsMessage(
        externalId = entity.externalId,
        conversationId = entity.conversationId,
        conversationType = entity.conversationType,
        conversationName = entity.conversationName,
        senderId = entity.senderId,
        senderName = entity.senderName,
        messageType = entity.messageType,
        content = entity.content,
        contentStatus = entity.contentStatus,
        sentAt = entity.sentAt,
        editedAt = entity.editedAt,
        replyToMessageId = entity.replyToMessageId,
        attachments = parseAttachments(entity.attachmentsJson),
        rawMetadata = entity.rawMetadataJson?.let {
            runCatching { json.parseToJsonElement(it) as? JsonObject }.getOrNull()
        },
    )

    fun entity(message: DwsMessage): DwsMessageEntity = DwsMessageEntity(
        externalId = message.externalId,
        conversationId = message.conversationId,
        conversationType = message.conversationType,
        conversationName = message.conversationName,
        senderId = message.senderId,
        senderName = message.senderName,
        messageType = message.messageType,
        content = message.content,
        contentStatus = message.contentStatus,
        sentAt = message.sentAt,
        editedAt = message.editedAt,
        replyToMessageId = message.replyToMessageId,
        attachmentsJson = JsonArray(message.attachments).toString(),
        rawMetadataJson = message.rawMetadata?.toString(),
    )

    fun ingestItem(entity: DwsMessageEntity): MessageIngestItem = MessageIngestItem(
        client_message_id = stableClientId(entity.externalId),
        external_id = entity.externalId,
        conversation_id = entity.conversationId,
        conversation_type = entity.conversationType,
        conversation_title = entity.conversationName.ifBlank { null },
        sender_id = entity.senderId,
        sender_name = entity.senderName,
        content = entity.content,
        content_type = when (entity.messageType) {
            "image", "file", "link", "rich" -> entity.messageType
            else -> "text"
        },
        received_at = Instant.ofEpochMilli(entity.sentAt).toString(),
        metadata = buildJsonObject {
            put("source_device", "android")
            put("content_status", entity.contentStatus)
            put("client_message_id", stableClientId(entity.externalId))
        },
        attachments = parseAttachments(entity.attachmentsJson),
    )

    fun stableClientId(externalId: String): String =
        UUID.nameUUIDFromBytes("$SOURCE:$externalId".toByteArray()).toString()

    fun parseAttachments(raw: String): List<JsonObject> =
        runCatching {
            (json.parseToJsonElement(raw) as? JsonArray)
                ?.mapNotNull { it as? JsonObject }
                .orEmpty()
        }.getOrDefault(emptyList())
}
