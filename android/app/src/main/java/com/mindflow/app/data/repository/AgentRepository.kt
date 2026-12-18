package com.mindflow.app.data.repository

import com.mindflow.app.data.remote.ApiErrors
import com.mindflow.app.data.remote.MindFlowApis
import com.mindflow.app.data.remote.dto.AgentApprovalDecisionRequest
import com.mindflow.app.data.remote.dto.AgentApprovalDto
import com.mindflow.app.data.remote.dto.AgentApprovalRejectRequest
import com.mindflow.app.data.remote.dto.AgentBudgetDto
import com.mindflow.app.data.remote.dto.AgentContextRefDto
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
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import java.util.UUID

data class AgentUiState(
    val loading: Boolean = false,
    val refreshing: Boolean = false,
    val error: String? = null,
    val message: String? = null,
    val overview: AgentOverviewDto? = null,
    val policy: AgentPolicyDto? = null,
    val runs: List<AgentRunDto> = emptyList(),
    val selectedRun: AgentRunDetailDto? = null,
    val selectedPlan: AgentPlanResponseDto? = null,
    val events: List<AgentEventDto> = emptyList(),
    val approvals: List<AgentApprovalDto> = emptyList(),
    val tools: List<AgentToolDefinitionDto> = emptyList(),
    val grants: List<AgentToolGrantDto> = emptyList(),
    val detailLoading: Boolean = false,
    val actionInFlight: String? = null,
)

/**
 * M8 Agent control-plane repository. Backend is authoritative for all
 * execution/permission decisions; this class only transports and displays.
 */
class AgentRepository(
    private val api: MindFlowApis?,
) {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)

    private val _state = MutableStateFlow(AgentUiState())
    val state: StateFlow<AgentUiState> = _state.asStateFlow()

    private val agentApi get() = api?.agent

    fun refresh() {
        if (_state.value.loading || _state.value.refreshing) return
        scope.launch { refreshInternal() }
    }

    private suspend fun refreshInternal() {
        val agent = agentApi
        if (agent == null) {
            _state.update { it.copy(error = "未连接后端") }
            return
        }
        val hasData = _state.value.overview != null
        _state.update {
            it.copy(
                loading = !hasData,
                refreshing = hasData,
                error = null,
            )
        }
        try {
            val overview = agent.overview()
            val policy = agent.policy()
            val runs = agent.runs().results
            val approvals = agent.approvals().results
            val tools = agent.tools().results
            val grants = agent.grants().results
            _state.update {
                it.copy(
                    overview = overview,
                    policy = policy,
                    runs = runs,
                    approvals = approvals,
                    tools = tools,
                    grants = grants,
                    loading = false,
                    refreshing = false,
                    error = null,
                )
            }
        } catch (exc: CancellationException) {
            throw exc
        } catch (exc: Exception) {
            _state.update {
                it.copy(
                    loading = false,
                    refreshing = false,
                    error = ApiErrors.message(exc),
                )
            }
        }
    }

    fun clearMessage() {
        _state.update { it.copy(message = null, error = null) }
    }

    fun createRun(
        goal: String,
        autonomyMode: String,
        budget: AgentBudgetDto = AgentBudgetDto(),
        contextRefs: List<AgentContextRefDto> = emptyList(),
    ) {
        val trimmed = goal.trim()
        if (trimmed.isEmpty()) {
            _state.update { it.copy(error = "请先输入目标") }
            return
        }
        launchAction("create_run") { agent ->
            val detail = agent.createRun(
                AgentRunCreateRequest(
                    goal = trimmed,
                    context_refs = contextRefs,
                    autonomy_mode = autonomyMode,
                    budget = budget,
                ),
                idempotencyKey = UUID.randomUUID().toString(),
            )
            _state.update {
                it.copy(
                    selectedRun = detail,
                    message = "已创建 Agent 运行 #${detail.id}",
                    error = null,
                )
            }
            loadRunExtrasInternal(agent, detail.id)
            refreshQuietly(agent)
        }
    }

    fun selectRun(runId: Long) {
        if (_state.value.detailLoading) return
        val agent = agentApi ?: return
        _state.update { it.copy(detailLoading = true, error = null) }
        scope.launch {
            try {
                val detail = agent.runDetail(runId)
                _state.update {
                    it.copy(
                        selectedRun = detail,
                        selectedPlan = agent.plan(runId),
                        events = agent.events(runId).results,
                        detailLoading = false,
                        error = null,
                    )
                }
            } catch (exc: CancellationException) {
                throw exc
            } catch (exc: Exception) {
                _state.update {
                    it.copy(detailLoading = false, error = ApiErrors.message(exc))
                }
            }
        }
    }

    fun selectPlanVersion(runId: Long, version: Int) {
        val agent = agentApi ?: return
        scope.launch {
            try {
                val plan = agent.plan(runId, version)
                _state.update { it.copy(selectedPlan = plan, error = null) }
            } catch (exc: CancellationException) {
                throw exc
            } catch (exc: Exception) {
                _state.update { it.copy(error = ApiErrors.message(exc)) }
            }
        }
    }

    fun refreshSelectedRun() {
        val run = _state.value.selectedRun ?: return
        selectRun(run.id)
    }

    fun cancelRun(runId: Long, reason: String = "") =
        runAction("cancel:$runId", "运行已取消") { agent ->
            val detail = agent.cancelRun(runId, AgentRunActionRequest(reason.trim().takeIf { it.isNotEmpty() }))
            _state.update { it.copy(selectedRun = detail) }
            loadRunExtrasInternal(agent, runId)
        }

    fun pauseRun(runId: Long) =
        runAction("pause:$runId", "运行已暂停") { agent ->
            val detail = agent.pauseRun(runId)
            _state.update { it.copy(selectedRun = detail) }
            loadRunExtrasInternal(agent, runId)
        }

    fun resumeRun(runId: Long) =
        runAction("resume:$runId", "运行已恢复") { agent ->
            val detail = agent.resumeRun(runId)
            _state.update { it.copy(selectedRun = detail) }
            loadRunExtrasInternal(agent, runId)
        }

    fun replanRun(runId: Long) =
        runAction("replan:$runId", "已请求重新规划") { agent ->
            val detail = agent.replanRun(runId)
            _state.update { it.copy(selectedRun = detail) }
            loadRunExtrasInternal(agent, runId)
        }

    private fun runAction(
        key: String,
        successMessage: String,
        block: suspend (com.mindflow.app.data.remote.AgentApi) -> Unit,
    ) {
        launchAction(key, successMessage) { agent ->
            block(agent)
            refreshQuietly(agent)
        }
    }

    private fun launchAction(
        key: String,
        successMessage: String? = null,
        block: suspend (com.mindflow.app.data.remote.AgentApi) -> Unit,
    ) {
        val agent = agentApi
        if (agent == null) {
            _state.update { it.copy(error = "未连接后端") }
            return
        }
        if (_state.value.actionInFlight != null) return
        _state.update {
            it.copy(actionInFlight = key, error = null, message = null)
        }
        scope.launch {
            try {
                block(agent)
                if (successMessage != null) {
                    _state.update { it.copy(message = successMessage, error = null) }
                }
            } catch (exc: CancellationException) {
                throw exc
            } catch (exc: Exception) {
                _state.update { it.copy(error = ApiErrors.message(exc)) }
            } finally {
                _state.update {
                    if (it.actionInFlight == key) it.copy(actionInFlight = null) else it
                }
            }
        }
    }

    private suspend fun loadRunExtrasInternal(agent: com.mindflow.app.data.remote.AgentApi, runId: Long) {
        runCatching { agent.runDetail(runId) }.onSuccess { detail ->
            _state.update { it.copy(selectedRun = detail) }
        }
        runCatching { agent.plan(runId) }.onSuccess { plan ->
            _state.update { it.copy(selectedPlan = plan) }
        }
        runCatching { agent.events(runId).results }.onSuccess { events ->
            _state.update { it.copy(events = events) }
        }
    }

    private suspend fun refreshQuietly(agent: com.mindflow.app.data.remote.AgentApi) {
        runCatching {
            val overview = agent.overview()
            val runs = agent.runs().results
            val approvals = agent.approvals().results
            val policy = agent.policy()
            _state.update {
                it.copy(
                    overview = overview,
                    runs = runs,
                    approvals = approvals,
                    policy = policy,
                    error = null,
                )
            }
        }.onFailure { exc ->
            if (exc !is CancellationException) {
                // Keep existing data; surface a non-fatal refresh error message.
                _state.update { it.copy(message = "列表刷新失败：" + ApiErrors.message(exc)) }
            }
        }
    }

    fun approve(id: Long, note: String = "") {
        val runId = _state.value.selectedRun?.id
        launchAction("approval:$id", "已批准操作") { agent ->
            agent.approve(id, AgentApprovalDecisionRequest(note.trim().takeIf { it.isNotEmpty() }))
            val approvals = agent.approvals().results
            _state.update { it.copy(approvals = approvals) }
            val targetRunId = runId ?: approvals.firstOrNull { it.id == id }?.agent_run_id
            if (targetRunId != null) loadRunExtrasInternal(agent, targetRunId)
            refreshQuietly(agent)
        }
    }

    fun reject(id: Long, reason: String = "") {
        val runId = _state.value.selectedRun?.id
        launchAction("approval:$id", "已拒绝操作") { agent ->
            agent.reject(id, AgentApprovalRejectRequest(reason.trim().takeIf { it.isNotEmpty() }))
            val approvals = agent.approvals().results
            _state.update { it.copy(approvals = approvals) }
            val targetRunId = runId ?: approvals.firstOrNull { it.id == id }?.agent_run_id
            if (targetRunId != null) loadRunExtrasInternal(agent, targetRunId)
            refreshQuietly(agent)
        }
    }

    fun createGrant(
        toolName: String,
        projects: List<Long>,
        workspaces: List<String>,
        maxRiskLevel: String,
        approvalMode: String,
    ) {
        launchAction("grant_create:$toolName", "已授权工具 $toolName") { agent ->
            val granted = agent.createGrant(
                AgentToolGrantCreateRequest(
                    tool_name = toolName,
                    allowed_projects = projects,
                    allowed_workspaces = workspaces,
                    max_risk_level = maxRiskLevel,
                    approval_mode = approvalMode,
                )
            )
            _state.update {
                it.copy(
                    grants = it.grants.filterNot { g -> g.id == granted.id } + granted,
                )
            }
            refreshQuietly(agent)
        }
    }

    fun updateGrant(
        grantId: Long,
        enabled: Boolean? = null,
        projects: List<Long>? = null,
        workspaces: List<String>? = null,
        maxRiskLevel: String? = null,
        approvalMode: String? = null,
    ) {
        launchAction("grant_update:$grantId", "工具授权已更新") { agent ->
            val updated = agent.updateGrant(
                grantId,
                AgentToolGrantUpdateRequest(
                    enabled = enabled,
                    allowed_projects = projects,
                    allowed_workspaces = workspaces,
                    max_risk_level = maxRiskLevel,
                    approval_mode = approvalMode,
                ),
            )
            _state.update {
                it.copy(grants = it.grants.map { g -> if (g.id == updated.id) updated else g })
            }
            refreshQuietly(agent)
        }
    }

    fun revokeGrant(grantId: Long, reason: String = "") {
        launchAction("grant_revoke:$grantId", "工具授权已撤销") { agent ->
            val revoked = agent.revokeGrant(
                grantId,
                AgentGrantRevokeRequest(reason.trim().takeIf { it.isNotEmpty() }),
            )
            _state.update {
                it.copy(grants = it.grants.map { g -> if (g.id == revoked.id) revoked else g })
            }
            refreshQuietly(agent)
        }
    }

    fun savePolicy(request: AgentPolicyUpdateRequest) {
        launchAction("policy_save", "Agent 设置已保存") { agent ->
            val policy = agent.updatePolicy(request)
            _state.update { it.copy(policy = policy) }
            refreshQuietly(agent)
        }
    }

    fun setKillSwitch(enabled: Boolean, reason: String = "") {
        launchAction("kill_switch", if (enabled) "Kill Switch 已开启" else "Kill Switch 已关闭") { agent ->
            val policy = agent.killSwitch(
                AgentKillSwitchRequest(enabled = enabled, reason = reason.trim().takeIf { it.isNotEmpty() })
            )
            _state.update { it.copy(policy = policy) }
            refreshQuietly(agent)
        }
    }
}
