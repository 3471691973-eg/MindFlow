package com.mindflow.app.data.remote.dto

import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonElement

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
