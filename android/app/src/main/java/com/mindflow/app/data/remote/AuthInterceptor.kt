package com.mindflow.app.data.remote

import okhttp3.Interceptor
import okhttp3.Response
import java.util.UUID

/**
 * 统一添加认证头与请求追踪 ID；登录/注册/刷新接口不附加 access token。
 * 业务代码不得手写 Authorization。
 */
class AuthInterceptor(
    private val tokenStore: TokenStore,
) : Interceptor {

    override fun intercept(chain: Interceptor.Chain): Response {
        val original = chain.request()
        val builder = original.newBuilder()
            .header("Accept", "application/json")
            .header("X-Request-Id", UUID.randomUUID().toString())

        // /auth/me/ 需要 access token；只有注册 / 登录 / 刷新 / 退出不带认证头。
        if (!original.url.encodedPath.isTokenEndpoint()) {
            tokenStore.accessToken()
                ?.takeIf { it.isNotBlank() }
                ?.let { builder.header("Authorization", "Bearer $it") }
        }

        return chain.proceed(builder.build())
    }

    private fun String.isTokenEndpoint(): Boolean =
        endsWith("/auth/register/") ||
            endsWith("/auth/login/") ||
            endsWith("/auth/token/refresh/") ||
            endsWith("/auth/logout/")
}
