package com.mindflow.app.data.dws

import kotlinx.serialization.json.JsonObject

data class DwsAccount(
    val displayName: String = "",
    val status: String = "disconnected",
)

data class DwsStatus(
    val connected: Boolean = false,
    val account: DwsAccount = DwsAccount(),
    val backend: String = "unavailable",
    val isMock: Boolean = true,
    val version: String = "",
    val message: String = "",
)

data class DwsConversation(
    val id: String,
    val name: String,
    val type: String = "group",
    val enabled: Boolean = false,
    val lastSyncAt: Long? = null,
    val lastMessageAt: Long? = null,
    val unreadCount: Int = 0,
    val authorizationId: Long? = null,
    val authStatus: String = "unauthorized",
    val isAvailable: Boolean = true,
    val collectionEnabled: Boolean = false,
    val uploadEnabled: Boolean = false,
    val aiAnalysisEnabled: Boolean = false,
    val lastSyncStatus: String = "never",
    val lastSyncError: String? = null,
)

data class DwsMessage(
    val externalId: String,
    val conversationId: String,
    val conversationType: String = "unknown",
    val conversationName: String = "",
    val senderId: String? = null,
    val senderName: String? = null,
    val messageType: String = "text",
    val content: String = "",
    val contentStatus: String = "readable",
    val sentAt: Long,
    val editedAt: Long? = null,
    val replyToMessageId: String? = null,
    val attachments: List<JsonObject> = emptyList(),
    val rawMetadata: JsonObject? = null,
)

data class DwsHistoryPage(
    val messages: List<DwsMessage> = emptyList(),
    val complete: Boolean = false,
    val hasMore: Boolean = false,
    val nextCursor: String? = null,
    val stopReason: String = "unknown",
    val failures: List<String> = emptyList(),
)
