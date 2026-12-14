package com.mindflow.app.data.remote

import com.mindflow.app.data.remote.dto.AuthResponse
import com.mindflow.app.data.remote.dto.ChatRequest
import com.mindflow.app.data.remote.dto.ChatResponse
import com.mindflow.app.data.remote.dto.ConversationCreateRequest
import com.mindflow.app.data.remote.dto.ConversationDto
import com.mindflow.app.data.remote.dto.ExternalMessageDto
import com.mindflow.app.data.remote.dto.LoginRequest
import com.mindflow.app.data.remote.dto.MemoryEntryCreateRequest
import com.mindflow.app.data.remote.dto.MemoryEntryDto
import com.mindflow.app.data.remote.dto.MessageDto
import com.mindflow.app.data.remote.dto.InsightConfirmResponse
import com.mindflow.app.data.remote.dto.MessageIngestRequest
import com.mindflow.app.data.remote.dto.MessageIngestResponse
import com.mindflow.app.data.remote.dto.MessageInsightDto
import com.mindflow.app.data.remote.dto.MessageSyncRecordDto
import com.mindflow.app.data.remote.dto.MessageSyncRequest
import com.mindflow.app.data.remote.dto.Page
import com.mindflow.app.data.remote.dto.RefreshRequest
import com.mindflow.app.data.remote.dto.RegisterRequest
import com.mindflow.app.data.remote.dto.TokenPair
import com.mindflow.app.data.remote.dto.UserDto
import com.jakewharton.retrofit2.converter.kotlinx.serialization.asConverterFactory
import com.mindflow.app.BuildConfig
import kotlinx.serialization.json.Json
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.logging.HttpLoggingInterceptor
import retrofit2.Response
import retrofit2.Retrofit
import retrofit2.http.Body
import retrofit2.http.DELETE
import retrofit2.http.GET
import retrofit2.http.POST
import retrofit2.http.Path
import retrofit2.http.Query
import java.util.concurrent.TimeUnit

/**
 * 与 Django / DRF 后端的接口约定。
 * 任务与事件目前仍是本地演示数据，后端尚未实现对应接口，因此不在此声明。
 */
interface AuthApi {

    @POST("auth/register/")
    suspend fun register(@Body body: RegisterRequest): AuthResponse

    @POST("auth/login/")
    suspend fun login(@Body body: LoginRequest): AuthResponse

    @POST("auth/token/refresh/")
    suspend fun refresh(@Body body: RefreshRequest): TokenPair

    @POST("auth/logout/")
    suspend fun logout(@Body body: RefreshRequest): Response<Unit>

    @GET("auth/me/")
    suspend fun me(): UserDto
}

interface AiApi {

    @GET("ai/conversations/")
    suspend fun conversations(@Query("page_size") pageSize: Int = 20): Page<ConversationDto>

    @POST("ai/conversations/")
    suspend fun createConversation(@Body body: ConversationCreateRequest): ConversationDto

    @GET("ai/conversations/{id}/messages/")
    suspend fun messages(
        @Path("id") conversationId: Long,
        @Query("page_size") pageSize: Int = 100,
    ): Page<MessageDto>

    @POST("ai/conversations/{id}/messages/")
    suspend fun send(
        @Path("id") conversationId: Long,
        @Body body: ChatRequest,
    ): ChatResponse
}

interface MemoryApi {

    @GET("memory/entries/")
    suspend fun entries(
        @Query("page_size") pageSize: Int = 100,
        @Query("ordering") ordering: String = "-importance",
    ): Page<MemoryEntryDto>

    @POST("memory/entries/")
    suspend fun createEntry(@Body body: MemoryEntryCreateRequest): MemoryEntryDto

    @DELETE("memory/entries/{id}/")
    suspend fun deleteEntry(@Path("id") entryId: Long): Response<Unit>
}

interface MessageApi {

    @POST("messages/ingest")
    suspend fun ingest(@Body body: MessageIngestRequest): MessageIngestResponse

    @GET("messages/")
    suspend fun list(
        @Query("source") source: String? = "dingtalk",
        @Query("conversation_id") conversationId: String? = null,
        @Query("page_size") pageSize: Int = 100,
    ): Page<ExternalMessageDto>

    @POST("messages/sync-records")
    suspend fun reportSync(@Body body: MessageSyncRequest): MessageSyncRecordDto

    @GET("messages/insights")
    suspend fun insights(
        @Query("status") status: String? = "pending",
        @Query("page_size") pageSize: Int = 100,
    ): Page<MessageInsightDto>

    @POST("messages/insights/{id}/confirm")
    suspend fun confirmInsight(@Path("id") id: Long): InsightConfirmResponse

    @POST("messages/insights/{id}/ignore")
    suspend fun ignoreInsight(@Path("id") id: Long): MessageInsightDto
}

/** 一次构建、全应用复用；token 由 AuthInterceptor / TokenAuthenticator 统一维护。 */
class MindFlowApis(
    val auth: AuthApi,
    val ai: AiApi,
    val memory: MemoryApi,
    val messages: MessageApi,
    val tokenStore: TokenStore,
)

object ApiFactory {

    private val json = Json {
        ignoreUnknownKeys = true
        encodeDefaults = true
        explicitNulls = false
    }

    fun create(baseUrl: String, tokenStore: TokenStore): MindFlowApis {
        val normalizedBaseUrl = ensureTrailingSlash(baseUrl)
        val logging = HttpLoggingInterceptor().apply {
            // 仅 debug 记录方法 / URL / 状态码，不记录请求与响应正文。
            level = if (BuildConfig.DEBUG) {
                HttpLoggingInterceptor.Level.BASIC
            } else {
                HttpLoggingInterceptor.Level.NONE
            }
        }
        val baseClient = OkHttpClient.Builder()
            .connectTimeout(10, TimeUnit.SECONDS)
            .readTimeout(75, TimeUnit.SECONDS)
            .writeTimeout(30, TimeUnit.SECONDS)
            .addInterceptor(logging)
            .build()

        val authApi = retrofit(normalizedBaseUrl, baseClient).create(AuthApi::class.java)

        val authedClient = baseClient.newBuilder()
            .addInterceptor(AuthInterceptor(tokenStore))
            .authenticator(TokenAuthenticator(tokenStore, authApi))
            .build()

        val authedRetrofit = retrofit(normalizedBaseUrl, authedClient)
        return MindFlowApis(
            auth = authApi,
            ai = authedRetrofit.create(AiApi::class.java),
            memory = authedRetrofit.create(MemoryApi::class.java),
            messages = authedRetrofit.create(MessageApi::class.java),
            tokenStore = tokenStore,
        )
    }

    private fun retrofit(baseUrl: String, client: OkHttpClient): Retrofit = Retrofit.Builder()
        .baseUrl(baseUrl)
        .client(client)
        .addConverterFactory(json.asConverterFactory("application/json".toMediaType()))
        .build()

    private fun ensureTrailingSlash(url: String): String =
        if (url.endsWith("/")) url else "$url/"
}
