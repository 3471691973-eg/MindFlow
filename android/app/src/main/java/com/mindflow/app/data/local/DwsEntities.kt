package com.mindflow.app.data.local

import androidx.room.Entity
import androidx.room.Index
import androidx.room.PrimaryKey

@Entity(
    tableName = "dws_conversations",
    indices = [Index("enabled"), Index("lastMessageAt")],
)
data class DwsConversationEntity(
    @PrimaryKey val id: String,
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

@Entity(
    tableName = "dws_messages",
    primaryKeys = ["source", "externalId"],
    indices = [
        Index(value = ["conversationId", "sentAt"]),
        Index(value = ["syncStatus"]),
    ],
)
data class DwsMessageEntity(
    val source: String = "dingtalk",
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
    val attachmentsJson: String = "[]",
    val rawMetadataJson: String? = null,
    val collectedAt: Long = System.currentTimeMillis(),
    val syncStatus: String = "local",
    val createdAt: Long = System.currentTimeMillis(),
)

@Entity(
    tableName = "dws_cursors",
    primaryKeys = ["source", "conversationId"],
)
data class DwsCursorEntity(
    val source: String = "dingtalk",
    val conversationId: String,
    val cursor: String? = null,
    val complete: Boolean = false,
    val updatedAt: Long = System.currentTimeMillis(),
)

@Entity(
    tableName = "dws_outbox",
    indices = [Index("status"), Index(value = ["source", "externalId"], unique = true)],
)
data class DwsOutboxEntity(
    @PrimaryKey(autoGenerate = true) val id: Long = 0,
    val source: String = "dingtalk",
    val externalId: String,
    val conversationId: String = "",
    val payloadJson: String,
    val status: String = "pending",
    val attempts: Int = 0,
    val lastError: String? = null,
    val createdAt: Long = System.currentTimeMillis(),
    val updatedAt: Long = System.currentTimeMillis(),
)

@Entity(tableName = "dws_account")
data class DwsAccountEntity(
    @PrimaryKey val id: Int = 1,
    val displayName: String = "",
    val status: String = "disconnected",
    val backend: String = "unavailable",
    val isMock: Boolean = true,
    val lastCheckedAt: Long = System.currentTimeMillis(),
)
