package com.mindflow.app.core.network

import java.io.IOException
import java.net.SocketTimeoutException
import kotlinx.serialization.SerializationException
import retrofit2.HttpException

object ApiErrorMapper {
    fun fromThrowable(throwable: Throwable): AppError = when (throwable) {
        is SocketTimeoutException -> AppError.Timeout
        is HttpException -> {
            val status = throwable.code()
            val requestId = throwable.response()?.headers()?.get("X-Request-Id")
            if (status == 401) {
                AppError.Unauthorized(code = "HTTP_401")
            } else {
                AppError.Api(
                    status = status,
                    code = "HTTP_$status",
                    message = throwable.message().orEmpty(),
                    requestId = requestId,
                )
            }
        }
        is SerializationException -> AppError.Serialization
        is IOException -> AppError.Network
        else -> AppError.Unknown(throwable)
    }
}
