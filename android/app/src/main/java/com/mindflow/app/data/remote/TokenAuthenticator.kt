package com.mindflow.app.data.remote

import com.mindflow.app.data.remote.dto.RefreshRequest
import kotlinx.coroutines.runBlocking
import okhttp3.Authenticator
import okhttp3.Request
import okhttp3.Response
import okhttp3.Route

/**
 * 401 统一处理：
 * 1. 认证接口自身失败不重试；
 * 2. 同一时刻只允许一个刷新请求，其他请求复用刷新后的新 token；
 * 3. 刷新失败立即清除本地 token，让上层回到登录页。
 */
class TokenAuthenticator(
    private val tokenStore: TokenStore,
    private val authApi: AuthApi,
) : Authenticator {

    private val lock = Any()

    override fun authenticate(route: Route?, response: Response): Request? {
        if (response.request.url.encodedPath.isTokenEndpoint()) return null
        if (response.priorResponseCount() >= 1) return null

        val failedToken = response.request.header("Authorization")
            ?.removePrefix("Bearer ")
            ?.trim()

        synchronized(lock) {
            val currentToken = tokenStore.accessToken()
            if (!currentToken.isNullOrBlank() && currentToken != failedToken) {
                // 其他线程已经完成刷新，直接使用新 token 重放。
                return response.request.withToken(currentToken)
            }

            val refreshToken = tokenStore.refreshToken() ?: return null
            val pair = try {
                runBlocking { authApi.refresh(RefreshRequest(refreshToken)) }
            } catch (exc: Exception) {
                tokenStore.clearTokens()
                return null
            }

            tokenStore.saveTokens(pair.access, pair.refresh ?: refreshToken)
            return response.request.withToken(pair.access)
        }
    }

    private fun Request.withToken(token: String): Request =
        newBuilder().header("Authorization", "Bearer $token").build()

    private fun Response.priorResponseCount(): Int {
        var count = 0
        var prior = priorResponse
        while (prior != null) {
            count += 1
            prior = prior.priorResponse
        }
        return count
    }

    private fun String.isTokenEndpoint(): Boolean =
        endsWith("/auth/register/") ||
            endsWith("/auth/login/") ||
            endsWith("/auth/token/refresh/") ||
            endsWith("/auth/logout/")
}
