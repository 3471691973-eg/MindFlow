package com.mindflow.app.data.remote.dto

import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject

/**
 * 后端分页响应：{count, next, previous, results}。
 * 契约见 docs/api/API_CONVENTIONS.md §5.1。
 */
@Serializable
data class Page<T>(
    val count: Int = 0,
    val next: String? = null,
    val previous: String? = null,
    val results: List<T> = emptyList(),
)

@Serializable
data class ApiError(
    val code: String = "UNKNOWN",
    val message: String = "请求失败",
    val details: JsonElement? = null,
    val request_id: String? = null,
)

@Serializable
data class ErrorEnvelope(
    val error: ApiError? = null,
)

// ---------------------------------------------------------------
// 认证
// ---------------------------------------------------------------

@Serializable
data class LoginRequest(
    val username: String,
    val password: String,
)

@Serializable
data class RegisterRequest(
    val username: String,
    val email: String? = null,
    val password: String,
    val password_confirm: String,
    val display_name: String? = null,
    val timezone: String = "Asia/Shanghai",
)

@Serializable
data class RefreshRequest(
    val refresh: String,
)

@Serializable
data class UserDto(
    val id: Long,
    val username: String,
    val email: String? = null,
    val display_name: String = "",
    val timezone: String = "Asia/Shanghai",
    val created_at: String = "",
)

@Serializable
data class TokenPair(
    val access: String,
    val refresh: String? = null,
    val token_type: String = "Bearer",
    val expires_in: Long = 0,
)

@Serializable
data class AuthResponse(
    val user: UserDto,
    val access: String,
    val refresh: String,
    val token_type: String = "Bearer",
    val expires_in: Long = 0,
)

// ---------------------------------------------------------------
// AI 对话
// ---------------------------------------------------------------

@Serializable
data class ConversationDto(
    val id: Long,
    val title: String = "",
    val model: String = "",
    val status: String = "active",
    val last_message_at: String? = null,
    val created_at: String = "",
    val updated_at: String = "",
)

@Serializable
data class MessageUsage(
    val prompt_tokens: Int? = null,
    val completion_tokens: Int? = null,
    val total_tokens: Int? = null,
)

@Serializable
data class MessageDto(
    val id: Long,
    val role: String,
    val content: String,
    val status: String = "completed",
    val model: String? = null,
    val usage: MessageUsage? = null,
    val error_code: String? = null,
    val created_at: String = "",
)

@Serializable
data class ConversationCreateRequest(
    val title: String? = null,
)

@Serializable
data class ChatRequest(
    val content: String,
    val client_message_id: String? = null,
)

@Serializable
data class ChatResponse(
    val user_message: MessageDto,
    val assistant_message: MessageDto? = null,
    val conversation: ConversationDto,
)

// ---------------------------------------------------------------
// 长期记忆
// ---------------------------------------------------------------

@Serializable
data class MemoryEntryDto(
    val id: Long,
    val category: String,
    val text: String,
    val keywords: List<String> = emptyList(),
    val importance: Int = 5,
    val confidence: Double = 1.0,
    val status: String = "active",
    val source_type: String = "user_stated",
    val evidence: String = "",
    val never_mention: Boolean = false,
    val expires_at: String? = null,
    val created_at: String = "",
    val updated_at: String = "",
)

@Serializable
data class MemoryEntryCreateRequest(
    val text: String,
    val category: String,
    val keywords: List<String> = emptyList(),
    val importance: Int = 5,
    val confidence: Double = 1.0,
    val evidence: String = "",
)

// ---------------------------------------------------------------
// 外部消息（DWS / 通知 / 分享）
// ---------------------------------------------------------------

@Serializable
data class ExternalMessageDto(
    val id: Long,
    val source: String = "dingtalk",
    val app_package: String? = null,
    val app_name: String? = null,
    val sender_id: String? = null,
    val sender_name: String? = null,
    val conversation_id: String? = null,
    val conversation_type: String = "unknown",
    val conversation_title: String? = null,
    val content: String = "",
    val content_type: String = "text",
    val received_at: String = "",
    val attachments: List<JsonObject> = emptyList(),
    val metadata: JsonObject? = null,
    val ai_status: String = "pending",
    val created_at: String = "",
)

@Serializable
data class MessageIngestItem(
    val client_message_id: String? = null,
    val external_id: String? = null,
    val app_package: String? = null,
    val app_name: String? = null,
    val sender_id: String? = null,
    val sender_name: String? = null,
    val conversation_id: String? = null,
    val conversation_type: String = "unknown",
    val conversation_title: String? = null,
    val content: String = "",
    val content_type: String = "text",
    val received_at: String,
    val metadata: JsonObject? = null,
    val attachments: List<JsonObject> = emptyList(),
)

@Serializable
data class MessageIngestRequest(
    val source: String,
    val items: List<MessageIngestItem>,
)

@Serializable
data class MessageIngestResult(
    val client_message_id: String? = null,
    val id: Long? = null,
    val status: String = "rejected",
    val error_code: String? = null,
)

@Serializable
data class MessageIngestResponse(
    val accepted: Int = 0,
    val duplicates: Int = 0,
    val rejected: Int = 0,
    val results: List<MessageIngestResult> = emptyList(),
)

@Serializable
data class MessageSyncRequest(
    val source: String = "dingtalk",
    val mode: String = "history",
    val conversation_id: String? = null,
    val status: String = "queued",
    val cursor: JsonObject? = null,
    val items_fetched: Int = 0,
    val items_created: Int = 0,
    val duplicates: Int = 0,
    val failures: Int = 0,
    val complete: Boolean = false,
    val error_code: String? = null,
    val error_message: String? = null,
)

@Serializable
data class MessageSyncRecordDto(
    val id: Long,
    val source: String = "dingtalk",
    val mode: String = "history",
    val conversation_id: String? = null,
    val status: String = "queued",
    val cursor: JsonObject? = null,
    val items_fetched: Int = 0,
    val items_created: Int = 0,
    val duplicates: Int = 0,
    val failures: Int = 0,
    val complete: Boolean = false,
    val error_code: String? = null,
    val error_message: String? = null,
    val started_at: String? = null,
    val finished_at: String? = null,
    val created_at: String = "",
    val updated_at: String = "",
)

@Serializable
data class MessageInsightDto(
    val id: Long,
    val message_id: Long = 0,
    val kind: String = "important",
    val title: String = "",
    val content: String = "",
    val reason: String = "",
    val confidence: Double = 0.0,
    val payload: JsonObject? = null,
    val status: String = "pending",
    val created_at: String = "",
    val updated_at: String = "",
)

@Serializable
data class InsightConfirmResponse(
    val insight: MessageInsightDto,
    val result_type: String = "insight",
    val task_id: Long? = null,
    val memory_entry_id: Long? = null,
)
