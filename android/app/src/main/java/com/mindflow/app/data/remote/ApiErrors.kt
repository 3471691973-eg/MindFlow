package com.mindflow.app.data.remote

import com.mindflow.app.data.remote.dto.ErrorEnvelope
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import retrofit2.HttpException
import java.io.IOException
import java.net.SocketTimeoutException

/**
 * 把后端 {error: {code, message, details}} 与网络异常映射为可直接展示的中文文案。
 * 契约见 docs/api/API_CONVENTIONS.md §3.2。
 */
object ApiErrors {

    private val json = Json { ignoreUnknownKeys = true }

    fun message(throwable: Throwable): String = when (throwable) {
        is HttpException -> httpMessage(throwable)
        is SocketTimeoutException -> "请求超时，请稍后重试"
        is IOException -> "无法连接后端，请确认服务已启动"
        else -> throwable.message?.takeIf { it.isNotBlank() } ?: "未知错误"
    }

    private fun httpMessage(exception: HttpException): String {
        val body = runCatching { exception.response()?.errorBody()?.string() }.getOrNull()
        val envelope = body
            ?.takeIf { it.isNotBlank() }
            ?.let { runCatching { json.decodeFromString(ErrorEnvelope.serializer(), it) }.getOrNull() }
        val apiError = envelope?.error
        val detailText = detailText(apiError?.details)

        return when {
            apiError == null -> "请求失败 (${exception.code()})"
            apiError.code == "VALIDATION_ERROR" && detailText != null -> detailText
            apiError.message.isNotBlank() -> apiError.message
            detailText != null -> detailText
            else -> "请求失败 (${exception.code()})"
        }
    }

    private fun detailText(element: kotlinx.serialization.json.JsonElement?): String? {
        val obj = element as? JsonObject ?: return null
        return obj.entries.flatMap { (field, value) ->
            when (value) {
                is JsonArray -> value.mapNotNull { item ->
                    (item as? JsonPrimitive)?.contentOrNull?.let { "$field: $it" }
                }

                is JsonPrimitive -> listOfNotNull(value.contentOrNull?.let { "$field: $it" })
                else -> emptyList()
            }
        }.joinToString("；").ifBlank { null }
    }
}
