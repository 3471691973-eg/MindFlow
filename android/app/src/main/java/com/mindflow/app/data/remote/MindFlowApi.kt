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
import com.mindflow.app.data.remote.dto.AIInsightDto
import com.mindflow.app.data.remote.dto.AuthorizationActionRequest
import com.mindflow.app.data.remote.dto.AuthorizationUpdateRequest
import com.mindflow.app.data.remote.dto.ConversationAuthorizationDto
import com.mindflow.app.data.remote.dto.ConversationAuthorizationEventDto
import com.mindflow.app.data.remote.dto.ConversationSyncRequest
import com.mindflow.app.data.remote.dto.ConversationSyncResponse
import com.mindflow.app.data.remote.dto.AnalysisContextUpdateRequest
import com.mindflow.app.data.remote.dto.AnalysisRunDto
import com.mindflow.app.data.remote.dto.AnalysisStatusDto
import com.mindflow.app.data.remote.dto.AnalysisTriggerRequest
import com.mindflow.app.data.remote.dto.AnalysisTriggerResponse
import com.mindflow.app.data.remote.dto.BackendProjectDto
import com.mindflow.app.data.remote.dto.BackendTaskDto
import com.mindflow.app.data.remote.dto.ConversationContextDto
import com.mindflow.app.data.remote.dto.EvidenceReferenceDto
import com.mindflow.app.data.remote.dto.InsightConfirmResponse
import com.mindflow.app.data.remote.dto.NoteRequest
import com.mindflow.app.data.remote.dto.ProjectCreateRequest
import com.mindflow.app.data.remote.dto.ProjectFeedDto
import com.mindflow.app.data.remote.dto.TaskCreateRequest
import com.mindflow.app.data.remote.dto.TaskEvidenceResponseDto
import com.mindflow.app.data.remote.dto.TaskUpdateRequest
import com.mindflow.app.data.remote.dto.TaskCandidateAcceptRequest
import com.mindflow.app.data.remote.dto.TaskCandidateAcceptResponse
import com.mindflow.app.data.remote.dto.TaskCandidateDto
import com.mindflow.app.data.remote.dto.WorkbenchOverviewDto
import com.mindflow.app.data.remote.dto.AgentApprovalDecisionRequest
import com.mindflow.app.data.remote.dto.AgentApprovalDto
import com.mindflow.app.data.remote.dto.AgentApprovalRejectRequest
import com.mindflow.app.data.remote.dto.AgentEventDto
import com.mindflow.app.data.remote.dto.AgentGrantRevokeRequest
import com.mindflow.app.data.remote.dto.AgentKillSwitchRequest
import com.mindflow.app.data.remote.dto.AgentOverviewDto
import com.mindflow.app.data.remote.dto.AgentPlanResponseDto
import com.mindflow.app.data.remote.dto.AgentPolicyDto
import com.mindflow.app.data.remote.dto.AgentPolicyUpdateRequest
import com.mindflow.app.data.remote.dto.AgentRunActionRequest
import com.mindflow.app.data.remote.dto.AgentRunCreateRequest
import com.mindflow.app.data.remote.dto.AgentRunDetailDto
import com.mindflow.app.data.remote.dto.AgentRunDto
import com.mindflow.app.data.remote.dto.AgentToolDefinitionDto
import com.mindflow.app.data.remote.dto.AgentToolGrantCreateRequest
import com.mindflow.app.data.remote.dto.AgentToolGrantDto
import com.mindflow.app.data.remote.dto.AgentToolGrantUpdateRequest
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
import retrofit2.http.Header
import retrofit2.http.PATCH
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

    @GET("messages/conversation-authorizations")
    suspend fun conversationAuthorizations(
        @Query("source") source: String? = "dingtalk",
        @Query("status") status: String? = null,
        @Query("page_size") pageSize: Int = 100,
    ): Page<ConversationAuthorizationDto>

    @POST("messages/conversation-authorizations/sync")
    suspend fun syncConversationAuthorizations(
        @Body body: ConversationSyncRequest,
    ): ConversationSyncResponse

    @PATCH("messages/conversation-authorizations/{id}")
    suspend fun updateConversationAuthorization(
        @Path("id") id: Long,
        @Body body: AuthorizationUpdateRequest,
    ): ConversationAuthorizationDto

    @POST("messages/conversation-authorizations/{id}/grant")
    suspend fun grantConversationAuthorization(
        @Path("id") id: Long,
        @Body body: AuthorizationActionRequest = AuthorizationActionRequest(),
    ): ConversationAuthorizationDto

    @POST("messages/conversation-authorizations/{id}/pause")
    suspend fun pauseConversationAuthorization(
        @Path("id") id: Long,
        @Body body: AuthorizationActionRequest = AuthorizationActionRequest(),
    ): ConversationAuthorizationDto

    @POST("messages/conversation-authorizations/{id}/resume")
    suspend fun resumeConversationAuthorization(
        @Path("id") id: Long,
        @Body body: AuthorizationActionRequest = AuthorizationActionRequest(),
    ): ConversationAuthorizationDto

    @POST("messages/conversation-authorizations/{id}/revoke")
    suspend fun revokeConversationAuthorization(
        @Path("id") id: Long,
        @Body body: AuthorizationActionRequest = AuthorizationActionRequest(),
    ): ConversationAuthorizationDto

    @GET("messages/conversation-authorization-events")
    suspend fun conversationAuthorizationEvents(
        @Query("conversation_id") conversationId: String? = null,
        @Query("page_size") pageSize: Int = 50,
    ): Page<ConversationAuthorizationEventDto>
}

interface IntelligenceApi {

    @GET("messages/intelligence/overview")
    suspend fun overview(
        @Query("since") since: String? = null,
        @Query("until") until: String? = null,
        @Query("project_id") projectId: Long? = null,
    ): WorkbenchOverviewDto

    @GET("messages/intelligence/insights")
    suspend fun insights(
        @Query("status") status: String? = null,
        @Query("kind") kind: String? = null,
        @Query("project_id") projectId: Long? = null,
        @Query("conversation_id") conversationId: String? = null,
        @Query("page_size") pageSize: Int = 50,
    ): Page<AIInsightDto>

    @GET("messages/intelligence/insights/{id}")
    suspend fun insightDetail(@Path("id") id: Long): AIInsightDto

    @GET("messages/intelligence/insights/{id}/evidence")
    suspend fun insightEvidence(@Path("id") id: Long): List<EvidenceReferenceDto>

    @POST("messages/intelligence/insights/{id}/confirm")
    suspend fun confirmInsight(
        @Path("id") id: Long,
        @Body body: NoteRequest = NoteRequest(),
    ): AIInsightDto

    @POST("messages/intelligence/insights/{id}/ignore")
    suspend fun ignoreInsight(
        @Path("id") id: Long,
        @Body body: NoteRequest = NoteRequest(),
    ): AIInsightDto

    @GET("messages/task-candidates")
    suspend fun taskCandidates(
        @Query("status") status: String? = "pending",
        @Query("action") action: String? = null,
        @Query("project_id") projectId: Long? = null,
        @Query("conversation_id") conversationId: String? = null,
        @Query("page_size") pageSize: Int = 50,
    ): Page<TaskCandidateDto>

    @GET("messages/task-candidates/{id}")
    suspend fun taskCandidateDetail(@Path("id") id: Long): TaskCandidateDto

    @GET("messages/task-candidates/{id}/evidence")
    suspend fun taskCandidateEvidence(@Path("id") id: Long): List<EvidenceReferenceDto>

    @PATCH("messages/task-candidates/{id}")
    suspend fun editTaskCandidate(
        @Path("id") id: Long,
        @Body body: TaskCandidateAcceptRequest,
    ): TaskCandidateDto

    @POST("messages/task-candidates/{id}/accept")
    suspend fun acceptTaskCandidate(
        @Path("id") id: Long,
        @Body body: TaskCandidateAcceptRequest = TaskCandidateAcceptRequest(),
    ): TaskCandidateAcceptResponse

    @POST("messages/task-candidates/{id}/ignore")
    suspend fun ignoreTaskCandidate(
        @Path("id") id: Long,
        @Body body: NoteRequest = NoteRequest(),
    ): TaskCandidateDto

    @GET("messages/analysis-runs")
    suspend fun analysisRuns(
        @Query("status") status: String? = null,
        @Query("conversation_id") conversationId: String? = null,
        @Query("page_size") pageSize: Int = 20,
    ): Page<AnalysisRunDto>

    @POST("messages/analysis-runs")
    suspend fun triggerAnalysis(@Body body: AnalysisTriggerRequest): AnalysisTriggerResponse

    @GET("messages/analysis-runs/{id}")
    suspend fun analysisRunDetail(@Path("id") id: Long): AnalysisRunDto

    @POST("messages/analysis-runs/{id}/retry")
    suspend fun retryAnalysisRun(@Path("id") id: Long): AnalysisRunDto

    @GET("messages/analysis-status")
    suspend fun analysisStatus(
        @Query("conversation_id") conversationId: String,
        @Query("source") source: String? = null,
    ): AnalysisStatusDto

    @GET("messages/analysis-contexts")
    suspend fun analysisContexts(
        @Query("page_size") pageSize: Int = 50,
    ): Page<ConversationContextDto>

    @PATCH("messages/analysis-contexts/{id}")
    suspend fun updateAnalysisContext(
        @Path("id") id: Long,
        @Body body: AnalysisContextUpdateRequest,
    ): ConversationContextDto

    @GET("messages/intelligence/project-feed")
    suspend fun projectFeed(@Query("project_id") projectId: Long): ProjectFeedDto

    @GET("projects/")
    suspend fun projects(
        @Query("status") status: String? = null,
        @Query("page_size") pageSize: Int = 50,
    ): Page<BackendProjectDto>

    @POST("projects/")
    suspend fun createProject(@Body body: ProjectCreateRequest): BackendProjectDto

    @GET("tasks/")
    suspend fun tasks(
        @Query("project_id") projectId: Long? = null,
        @Query("status") status: String? = null,
        @Query("ordering") ordering: String = "-updated_at",
        @Query("page_size") pageSize: Int = 50,
    ): Page<BackendTaskDto>

    @GET("tasks/{id}")
    suspend fun taskDetail(@Path("id") id: Long): BackendTaskDto

    @GET("tasks/{id}/evidence")
    suspend fun taskEvidence(@Path("id") id: Long): TaskEvidenceResponseDto

    @POST("tasks/")
    suspend fun createTask(@Body body: TaskCreateRequest): BackendTaskDto

    @PATCH("tasks/{id}")
    suspend fun updateTask(@Path("id") id: Long, @Body body: TaskUpdateRequest): BackendTaskDto

    @POST("tasks/{id}/complete")
    suspend fun completeTask(@Path("id") id: Long): BackendTaskDto

    @POST("tasks/{id}/confirm")
    suspend fun confirmTask(@Path("id") id: Long): BackendTaskDto
}

interface AgentApi {

    @GET("agent/overview")
    suspend fun overview(): AgentOverviewDto

    @GET("agent/runs")
    suspend fun runs(
        @Query("status") status: String? = null,
        @Query("page_size") pageSize: Int = 50,
    ): Page<AgentRunDto>

    @POST("agent/runs")
    suspend fun createRun(
        @Body body: AgentRunCreateRequest,
        @Header("Idempotency-Key") idempotencyKey: String? = null,
    ): AgentRunDetailDto

    @GET("agent/runs/{id}")
    suspend fun runDetail(@Path("id") runId: Long): AgentRunDetailDto

    @POST("agent/runs/{id}/cancel")
    suspend fun cancelRun(
        @Path("id") runId: Long,
        @Body body: AgentRunActionRequest = AgentRunActionRequest(),
    ): AgentRunDetailDto

    @POST("agent/runs/{id}/pause")
    suspend fun pauseRun(
        @Path("id") runId: Long,
        @Body body: AgentRunActionRequest = AgentRunActionRequest(),
    ): AgentRunDetailDto

    @POST("agent/runs/{id}/resume")
    suspend fun resumeRun(
        @Path("id") runId: Long,
        @Body body: AgentRunActionRequest = AgentRunActionRequest(),
    ): AgentRunDetailDto

    @POST("agent/runs/{id}/replan")
    suspend fun replanRun(
        @Path("id") runId: Long,
        @Body body: AgentRunActionRequest = AgentRunActionRequest(),
    ): AgentRunDetailDto

    @GET("agent/runs/{id}/plan")
    suspend fun plan(
        @Path("id") runId: Long,
        @Query("version") version: Int? = null,
    ): AgentPlanResponseDto

    @GET("agent/runs/{id}/events")
    suspend fun events(
        @Path("id") runId: Long,
        @Query("after_sequence") afterSequence: Int? = null,
        @Query("page_size") pageSize: Int = 100,
    ): Page<AgentEventDto>

    @GET("agent/approvals")
    suspend fun approvals(
        @Query("status") status: String? = null,
        @Query("run_id") runId: Long? = null,
        @Query("page_size") pageSize: Int = 50,
    ): Page<AgentApprovalDto>

    @GET("agent/approvals/{id}")
    suspend fun approvalDetail(@Path("id") approvalId: Long): AgentApprovalDto

    @POST("agent/approvals/{id}/approve")
    suspend fun approve(
        @Path("id") approvalId: Long,
        @Body body: AgentApprovalDecisionRequest = AgentApprovalDecisionRequest(),
    ): AgentApprovalDto

    @POST("agent/approvals/{id}/reject")
    suspend fun reject(
        @Path("id") approvalId: Long,
        @Body body: AgentApprovalRejectRequest = AgentApprovalRejectRequest(),
    ): AgentApprovalDto

    @GET("agent/tools")
    suspend fun tools(@Query("page_size") pageSize: Int = 100): Page<AgentToolDefinitionDto>

    @GET("agent/tool-grants")
    suspend fun grants(@Query("page_size") pageSize: Int = 100): Page<AgentToolGrantDto>

    @POST("agent/tool-grants")
    suspend fun createGrant(@Body body: AgentToolGrantCreateRequest): AgentToolGrantDto

    @PATCH("agent/tool-grants/{id}")
    suspend fun updateGrant(
        @Path("id") grantId: Long,
        @Body body: AgentToolGrantUpdateRequest,
    ): AgentToolGrantDto

    @POST("agent/tool-grants/{id}/revoke")
    suspend fun revokeGrant(
        @Path("id") grantId: Long,
        @Body body: AgentGrantRevokeRequest = AgentGrantRevokeRequest(),
    ): AgentToolGrantDto

    @GET("agent/policy")
    suspend fun policy(): AgentPolicyDto

    @PATCH("agent/policy")
    suspend fun updatePolicy(@Body body: AgentPolicyUpdateRequest): AgentPolicyDto

    @POST("agent/kill-switch")
    suspend fun killSwitch(@Body body: AgentKillSwitchRequest): AgentPolicyDto
}

/** 一次构建、全应用复用；token 由 AuthInterceptor / TokenAuthenticator 统一维护。 */
class MindFlowApis(
    val auth: AuthApi,
    val ai: AiApi,
    val memory: MemoryApi,
    val messages: MessageApi,
    val intelligence: IntelligenceApi,
    val tokenStore: TokenStore,
    val agent: AgentApi? = null,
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
            intelligence = authedRetrofit.create(IntelligenceApi::class.java),
            tokenStore = tokenStore,
            agent = authedRetrofit.create(AgentApi::class.java),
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
