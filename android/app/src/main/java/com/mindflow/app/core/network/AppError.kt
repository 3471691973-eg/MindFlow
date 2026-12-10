package com.mindflow.app.core.network

sealed interface AppError {
    data object Network : AppError
    data object Timeout : AppError
    data object Serialization : AppError
    data class Unauthorized(val code: String) : AppError
    data class Api(
        val status: Int,
        val code: String,
        val message: String,
        val requestId: String?,
    ) : AppError
    data class Unknown(val cause: Throwable) : AppError
}
