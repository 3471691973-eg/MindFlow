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

// ---------------------------------------------------------------
// M7 AI 信息理解与智能工作台
// ---------------------------------------------------------------

@Serializable
data class EvidenceMessageDto(
    val id: Long,
    val external_id: String? = null,
    val source: String = "",
    val conversation_id: String? = null,
    val conversation_type: String = "unknown",
    val conversation_title: String? = null,
    val sender_id: String? = null,
    val sender_name: String? = null,
    val content: String = "",
    val content_type: String = "text",
    val sent_at: String? = null,
    val received_at: String = "",
    val is_edited: Boolean = false,
    val is_recalled: Boolean = false,
    val ai_status: String = "pending",
)

@Serializable
data class EvidenceReferenceDto(
    val id: Long = 0,
    val evidence_role: String = "primary",
    val evidence_type: String = "message",
    val position: Int = 0,
    val message: EvidenceMessageDto,
)

@Serializable
data class ProjectBriefDto(
    val id: Long,
    val name: String = "",
    val status: String = "active",
    val keywords: List<String> = emptyList(),
)

@Serializable
data class TaskBriefDto(
    val id: Long,
    val title: String = "",
    val status: String = "todo",
    val priority: String = "medium",
    val due_at: String? = null,
    val project_id: Long? = null,
)

@Serializable
data class AIInsightDto(
    val id: Long,
    val kind: String = "event",
    val title: String = "",
    val content: String = "",
    val reason: String = "",
    val severity: String = "",
    val time_expression: String = "",
    val normalized_at: String? = null,
    val time_precision: String = "unknown",
    val confidence: Double = 0.0,
    val confidence_level: String = "low",
    val model_confidence: Double = 0.0,
    val evidence_count: Int = 0,
    val requires_confirmation: Boolean = true,
    val project_id: Long? = null,
    val project: ProjectBriefDto? = null,
    val project_confidence: Double = 0.0,
    val project_status: String = "none",
    val status: String = "pending",
    val conversation_id: String = "",
    val payload: JsonObject? = null,
    val evidence: List<EvidenceReferenceDto> = emptyList(),
    val created_at: String = "",
    val updated_at: String = "",
)

@Serializable
data class TaskCandidateDto(
    val id: Long,
    val action: String = "create",
    val status: String = "pending",
    val title: String = "",
    val description: String = "",
    val reason: String = "",
    val assignee_type: String = "unassigned",
    val assignee_name: String? = null,
    val due_expression: String = "",
    val normalized_due_at: String? = null,
    val due_precision: String = "unknown",
    val priority: String = "medium",
    val project_id: Long? = null,
    val project: ProjectBriefDto? = null,
    val project_confidence: Double = 0.0,
    val project_status: String = "none",
    val target_task_id: Long? = null,
    val target_task: TaskBriefDto? = null,
    val accepted_task_id: Long? = null,
    val confidence: Double = 0.0,
    val confidence_level: String = "low",
    val model_confidence: Double = 0.0,
    val evidence_count: Int = 0,
    val requires_confirmation: Boolean = true,
    val conversation_id: String = "",
    val payload: JsonObject? = null,
    val evidence: List<EvidenceReferenceDto> = emptyList(),
    val accepted_at: String? = null,
    val ignored_at: String? = null,
    val created_at: String = "",
    val updated_at: String = "",
)

@Serializable
data class BackendTaskDto(
    val id: Long,
    val title: String = "",
    val description: String = "",
    val status: String = "todo",
    val priority: String = "medium",
    val due_at: String? = null,
    val due_expression: String = "",
    val due_precision: String = "unknown",
    val assignee_type: String = "unassigned",
    val assignee_name: String? = null,
    val project_id: Long? = null,
    val project_name: String? = null,
    val source: String = "manual",
    val source_message_id: Long? = null,
    val ai_generated: Boolean = false,
    val confidence: Double = 0.0,
    val completed_at: String? = null,
    val created_at: String = "",
    val updated_at: String = "",
)

@Serializable
data class TaskCandidateAcceptRequest(
    val title: String? = null,
    val description: String? = null,
    val priority: String? = null,
    val due_at: String? = null,
    val due_expression: String? = null,
    val due_precision: String? = null,
    val assignee_type: String? = null,
    val assignee_name: String? = null,
    val project_id: Long? = null,
)

@Serializable
data class TaskCandidateAcceptResponse(
    val candidate: TaskCandidateDto,
    val task: BackendTaskDto,
)

@Serializable
data class AnalysisRunDto(
    val id: Long,
    val source: String? = null,
    val conversation_id: String = "",
    val trigger: String = "ingest",
    val status: String = "pending",
    val force: Boolean = false,
    val message_count: Int = 0,
    val from_message_id: Long? = null,
    val to_message_id: Long? = null,
    val context_version: Int = 0,
    val model: String = "",
    val prompt_name: String = "",
    val prompt_version: String = "",
    val prompt_tokens: Int? = null,
    val completion_tokens: Int? = null,
    val total_tokens: Int? = null,
    val attempts: Int = 0,
    val max_attempts: Int = 3,
    val error_code: String = "",
    val error_message: String = "",
    val result_summary: JsonObject? = null,
    val scheduled_at: String? = null,
    val started_at: String? = null,
    val finished_at: String? = null,
    val created_at: String = "",
    val updated_at: String = "",
)

@Serializable
data class ConversationContextDto(
    val id: Long,
    val source: String = "",
    val conversation_id: String = "",
    val conversation_title: String = "",
    val conversation_type: String = "unknown",
    val analysis_enabled: Boolean = true,
    val context_version: Int = 0,
    val pending_analysis: Boolean = false,
    val pending_message_count: Int = 0,
    val last_analyzed_message_id: Long? = null,
    val last_analyzed_at: String? = null,
    val last_message_at: String? = null,
    val summary: String = "",
    val summary_evidence_ids: List<Long> = emptyList(),
    val created_at: String = "",
    val updated_at: String = "",
)

@Serializable
data class AnalysisStatusDto(
    val context: ConversationContextDto,
    val latest_run: AnalysisRunDto? = null,
    val recent_runs: List<AnalysisRunDto> = emptyList(),
)

@Serializable
data class AnalysisTriggerRequest(
    val conversation_id: String? = null,
    val source: String? = null,
    val force: Boolean = false,
)

@Serializable
data class AnalysisTriggerResponse(
    val scheduled: Int = 0,
    val runs: List<AnalysisRunDto> = emptyList(),
)

@Serializable
data class AnalysisContextUpdateRequest(
    val analysis_enabled: Boolean,
)

@Serializable
data class WorkbenchWindowDto(
    val from: String = "",
    val to: String = "",
)

@Serializable
data class WorkbenchSummariesDto(
    val insights: List<AIInsightDto> = emptyList(),
    val conversations: List<ConversationContextDto> = emptyList(),
)

@Serializable
data class WorkbenchProjectDto(
    val id: Long,
    val name: String = "",
    val status: String = "active",
    val keywords: List<String> = emptyList(),
    val pending_insights: Int = 0,
    val pending_task_candidates: Int = 0,
)

@Serializable
data class WorkbenchCountsDto(
    val important: Int = 0,
    val risks: Int = 0,
    val task_candidates: Int = 0,
    val summaries: Int = 0,
)

@Serializable
data class WorkbenchOverviewDto(
    val window: WorkbenchWindowDto = WorkbenchWindowDto(),
    val summaries: WorkbenchSummariesDto = WorkbenchSummariesDto(),
    val important: List<AIInsightDto> = emptyList(),
    val risk: List<AIInsightDto> = emptyList(),
    val task_candidates: List<TaskCandidateDto> = emptyList(),
    val projects: List<WorkbenchProjectDto> = emptyList(),
    val analysis_runs: List<AnalysisRunDto> = emptyList(),
    val counts: WorkbenchCountsDto = WorkbenchCountsDto(),
)

@Serializable
data class BackendProjectDto(
    val id: Long,
    val name: String = "",
    val description: String = "",
    val goals: String = "",
    val status: String = "active",
    val keywords: List<String> = emptyList(),
    val created_at: String = "",
    val updated_at: String = "",
)

@Serializable
data class ProjectFeedDto(
    val project: BackendProjectDto,
    val insights: List<AIInsightDto> = emptyList(),
    val task_candidates: List<TaskCandidateDto> = emptyList(),
    val tasks: List<BackendTaskDto> = emptyList(),
)

@Serializable
data class AnalysisFeedbackDto(
    val id: Long,
    val action: String = "",
    val insight_id: Long? = null,
    val task_candidate_id: Long? = null,
    val before: JsonObject? = null,
    val after: JsonObject? = null,
    val note: String = "",
    val fingerprint: String = "",
    val semantic_key: String = "",
    val created_at: String = "",
)

@Serializable
data class NoteRequest(
    val note: String = "",
)


@Serializable
data class TaskEvidenceResponseDto(
    val task_id: Long = 0,
    val messages: List<EvidenceMessageDto> = emptyList(),
)

@Serializable
data class TaskCreateRequest(
    val title: String,
    val description: String = "",
    val priority: String? = null,
    val due_at: String? = null,
    val due_expression: String = "",
    val due_precision: String = "unknown",
    val assignee_type: String = "unassigned",
    val assignee_name: String? = null,
    val project_id: Long? = null,
    val source_message_id: Long? = null,
    val client_request_id: String? = null,
)

@Serializable
data class TaskUpdateRequest(
    val title: String? = null,
    val description: String? = null,
    val priority: String? = null,
    val due_at: String? = null,
    val due_expression: String? = null,
    val due_precision: String? = null,
    val assignee_type: String? = null,
    val assignee_name: String? = null,
    val project_id: Long? = null,
    val status: String? = null,
)

@Serializable
data class ProjectCreateRequest(
    val name: String,
    val description: String = "",
    val goals: String = "",
    val keywords: List<String> = emptyList(),
)

// ---------------------------------------------------------------
// M7.2 会话级授权
// ---------------------------------------------------------------

@Serializable
data class ConversationAuthorizationDto(
    val id: Long,
    val source: String = "dingtalk",
    val conversation_id: String = "",
    val conversation_name: String = "",
    val conversation_type: String = "unknown",
    val status: String = "unauthorized",
    val authorization_status: String = "unauthorized",
    val is_available: Boolean = true,
    val collection_enabled: Boolean = false,
    val upload_enabled: Boolean = false,
    val ai_analysis_enabled: Boolean = false,
    val effective_collection: Boolean = false,
    val effective_upload: Boolean = false,
    val effective_ai_analysis: Boolean = false,
    val authorized_at: String? = null,
    val paused_at: String? = null,
    val revoked_at: String? = null,
    val last_sync_at: String? = null,
    val last_sync_status: String? = null,
    val last_sync_error: String? = null,
    val created_at: String = "",
    val updated_at: String = "",
)

@Serializable
data class ConversationSyncItem(
    val conversation_id: String,
    val name: String = "",
    val type: String = "unknown",
    val available: Boolean = true,
)

@Serializable
data class ConversationSyncRequest(
    val source: String = "dingtalk",
    val conversations: List<ConversationSyncItem>,
    val complete: Boolean = true,
)

@Serializable
data class ConversationSyncResponse(
    val synced: Int = 0,
    val authorizations: List<ConversationAuthorizationDto> = emptyList(),
)

@Serializable
data class AuthorizationUpdateRequest(
    val collection_enabled: Boolean? = null,
    val upload_enabled: Boolean? = null,
    val ai_analysis_enabled: Boolean? = null,
    val reason: String? = null,
)

@Serializable
data class AuthorizationActionRequest(
    val collection_enabled: Boolean? = null,
    val upload_enabled: Boolean? = null,
    val ai_analysis_enabled: Boolean? = null,
    val reason: String? = null,
)

@Serializable
data class ConversationAuthorizationEventDto(
    val id: Long,
    val authorization_id: Long? = null,
    val source_kind: String = "",
    val conversation_id: String = "",
    val action: String = "",
    val actor: String = "user",
    val before: JsonObject? = null,
    val after: JsonObject? = null,
    val reason: String = "",
    val created_at: String = "",
)

// ---------------------------------------------------------------
// M8 Agent 控制面
// ---------------------------------------------------------------

@Serializable
data class AgentProfileDto(
    val id: Long = 0,
    val name: String = "默认 Agent",
    val enabled: Boolean = true,
    val autonomy_mode: String = "supervised",
    val max_concurrent_runs: Int = 2,
    val created_at: String = "",
    val updated_at: String = "",
)

@Serializable
data class AgentPolicyDto(
    val id: Long = 0,
    val name: String = "默认策略",
    val enabled: Boolean = true,
    val autonomy_mode: String = "supervised",
    val default_risk_policy: String = "auto_low",
    val max_risk_level: String = "L2",
    val max_tool_calls: Int = 15,
    val max_model_calls: Int = 8,
    val max_total_tokens: Int = 20000,
    val max_execution_seconds: Int = 600,
    val max_retries: Int = 2,
    val max_replans: Int = 2,
    val allowed_projects: List<Long> = emptyList(),
    val allowed_workspaces: List<String> = emptyList(),
    val proactive_enabled: Boolean = false,
    val kill_switch: Boolean = false,
    val version: Int = 1,
    val profile: AgentProfileDto? = null,
    val created_at: String = "",
    val updated_at: String = "",
)

@Serializable
data class AgentPolicyUpdateRequest(
    val enabled: Boolean? = null,
    val autonomy_mode: String? = null,
    val default_risk_policy: String? = null,
    val max_risk_level: String? = null,
    val max_tool_calls: Int? = null,
    val max_model_calls: Int? = null,
    val max_total_tokens: Int? = null,
    val max_execution_seconds: Int? = null,
    val max_retries: Int? = null,
    val max_replans: Int? = null,
    val allowed_projects: List<Long>? = null,
    val allowed_workspaces: List<String>? = null,
    val proactive_enabled: Boolean? = null,
    val max_concurrent_runs: Int? = null,
    val profile_enabled: Boolean? = null,
)

@Serializable
data class AgentKillSwitchRequest(
    val enabled: Boolean,
    val reason: String? = null,
)

@Serializable
data class AgentBudgetDto(
    val max_tool_calls: Int? = null,
    val max_model_calls: Int? = null,
    val max_tokens: Int? = null,
    val max_execution_seconds: Int? = null,
)

@Serializable
data class AgentContextRefDto(
    val type: String,
    val id: Long? = null,
    val conversation_id: String? = null,
    val source: String? = null,
)

@Serializable
data class AgentRunCreateRequest(
    val goal: String,
    val context_refs: List<AgentContextRefDto> = emptyList(),
    val autonomy_mode: String? = null,
    val deadline: String? = null,
    val budget: AgentBudgetDto? = null,
    val idempotency_key: String? = null,
)

@Serializable
data class AgentRunActionRequest(
    val reason: String? = null,
)

@Serializable
data class AgentRunDto(
    val id: Long,
    val goal: String = "",
    val status: String = "queued",
    val autonomy_mode: String = "supervised",
    val trigger: String = "manual",
    val context_refs: JsonElement? = null,
    val policy_snapshot: JsonObject? = null,
    val risk_level: String = "",
    val plan_version: Int = 0,
    val execution_budget: JsonObject? = null,
    val budget_used: JsonObject? = null,
    val deadline: String? = null,
    val retry_count: Int = 0,
    val replan_count: Int = 0,
    val current_step_id: Long? = null,
    val result: JsonObject? = null,
    val error: JsonObject? = null,
    val created_at: String = "",
    val started_at: String? = null,
    val completed_at: String? = null,
    val cancelled_at: String? = null,
    val updated_at: String = "",
)

@Serializable
data class AgentStepDto(
    val id: Long,
    val step_key: String = "",
    val sequence: Int = 0,
    val title: String = "",
    val description: String = "",
    val step_type: String = "tool",
    val status: String = "pending",
    val dependencies: List<String> = emptyList(),
    val tool_name: String = "",
    val input_json: JsonElement? = null,
    val output_json: JsonElement? = null,
    val success_criteria: JsonElement? = null,
    val risk_level: String = "",
    val retry_count: Int = 0,
    val max_retries: Int = 2,
    val timeout_seconds: Int = 30,
    val started_at: String? = null,
    val completed_at: String? = null,
    val error: JsonElement? = null,
)

@Serializable
data class AgentPlanDto(
    val id: Long,
    val version: Int = 1,
    val goal_summary: String = "",
    val plan_json: JsonObject? = null,
    val assumptions: List<String> = emptyList(),
    val expected_outcome: String = "",
    val risk_assessment: JsonObject? = null,
    val created_by: String = "planner",
    val is_active: Boolean = true,
    val created_at: String = "",
    val steps: List<AgentStepDto> = emptyList(),
)

@Serializable
data class AgentPlanVersionDto(
    val id: Long,
    val version: Int = 1,
    val goal_summary: String = "",
    val expected_outcome: String = "",
    val risk_assessment: JsonObject? = null,
    val created_by: String = "planner",
    val is_active: Boolean = true,
    val created_at: String = "",
)

@Serializable
data class AgentPlanResponseDto(
    val run_id: Long,
    val active: AgentPlanDto? = null,
    val versions: List<AgentPlanVersionDto> = emptyList(),
)

@Serializable
data class AgentRunDetailDto(
    val id: Long,
    val goal: String = "",
    val status: String = "queued",
    val autonomy_mode: String = "supervised",
    val trigger: String = "manual",
    val context_refs: JsonElement? = null,
    val policy_snapshot: JsonObject? = null,
    val risk_level: String = "",
    val plan_version: Int = 0,
    val execution_budget: JsonObject? = null,
    val budget_used: JsonObject? = null,
    val deadline: String? = null,
    val retry_count: Int = 0,
    val replan_count: Int = 0,
    val current_step_id: Long? = null,
    val result: JsonObject? = null,
    val error: JsonObject? = null,
    val created_at: String = "",
    val started_at: String? = null,
    val completed_at: String? = null,
    val cancelled_at: String? = null,
    val updated_at: String = "",
    val active_plan: AgentPlanDto? = null,
    val steps: List<AgentStepDto> = emptyList(),
)

@Serializable
data class AgentEventDto(
    val id: Long,
    val event_type: String = "",
    val step_id: Long? = null,
    val payload_redacted: JsonObject? = null,
    val sequence: Int = 0,
    val created_at: String = "",
)

@Serializable
data class AgentApprovalDto(
    val id: Long,
    val agent_run_id: Long = 0,
    val agent_step_id: Long = 0,
    val tool_execution_id: Long? = null,
    val tool_name: String = "",
    val operation_summary: String = "",
    val risk_level: String = "L2",
    val reason: String = "",
    val input_preview: JsonObject? = null,
    val input_hash: String = "",
    val policy_version: Int = 1,
    val status: String = "pending",
    val expires_at: String? = null,
    val decided_at: String? = null,
    val rejection_reason: String = "",
    val created_at: String = "",
    val updated_at: String = "",
)

@Serializable
data class AgentApprovalDecisionRequest(val note: String? = null)

@Serializable
data class AgentApprovalRejectRequest(val reason: String? = null)

@Serializable
data class AgentToolDefinitionDto(
    val id: Long,
    val tool_name: String = "",
    val display_name: String = "",
    val description: String = "",
    val category: String = "",
    val input_schema: JsonElement? = null,
    val output_schema: JsonElement? = null,
    val risk_level: String = "L0",
    val enabled: Boolean = true,
    val timeout_seconds: Int = 30,
    val max_output_bytes: Int = 65536,
    val idempotent: Boolean = true,
    val requires_approval: Boolean = false,
    val version: String = "1",
)

@Serializable
data class AgentToolGrantDto(
    val id: Long,
    val tool_definition_id: Long = 0,
    val tool_name: String = "",
    val tool_display_name: String = "",
    val tool_risk_level: String = "L0",
    val enabled: Boolean = true,
    val allowed_projects: List<Long> = emptyList(),
    val allowed_workspaces: List<String> = emptyList(),
    val allowed_operations: List<String> = emptyList(),
    val max_risk_level: String = "L1",
    val approval_mode: String = "inherit",
    val expires_at: String? = null,
    val revoked_at: String? = null,
    val created_at: String = "",
    val updated_at: String = "",
)

@Serializable
data class AgentToolGrantCreateRequest(
    val tool_name: String? = null,
    val tool_definition_id: Long? = null,
    val enabled: Boolean = true,
    val allowed_projects: List<Long> = emptyList(),
    val allowed_workspaces: List<String> = emptyList(),
    val allowed_operations: List<String> = emptyList(),
    val max_risk_level: String = "L1",
    val approval_mode: String = "inherit",
    val expires_at: String? = null,
)

@Serializable
data class AgentToolGrantUpdateRequest(
    val enabled: Boolean? = null,
    val allowed_projects: List<Long>? = null,
    val allowed_workspaces: List<String>? = null,
    val allowed_operations: List<String>? = null,
    val max_risk_level: String? = null,
    val approval_mode: String? = null,
    val expires_at: String? = null,
)

@Serializable
data class AgentGrantRevokeRequest(val reason: String? = null)

@Serializable
data class AgentOverviewDto(
    val policy: AgentPolicyDto = AgentPolicyDto(),
    val active_runs: Int = 0,
    val completed_runs: Int = 0,
    val waiting_approvals: Int = 0,
    val recent_runs: List<AgentRunDto> = emptyList(),
)
