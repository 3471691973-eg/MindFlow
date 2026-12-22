package com.mindflow.app.ui

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.mindflow.app.MindFlowApplication
import com.mindflow.app.data.model.MemoryCategory
import com.mindflow.app.data.remote.dto.AgentBudgetDto
import com.mindflow.app.data.remote.dto.AgentContextRefDto
import com.mindflow.app.data.remote.dto.AgentPolicyUpdateRequest
import com.mindflow.app.data.remote.dto.TaskCandidateAcceptRequest
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.launch

class MindFlowViewModel(application: Application) : AndroidViewModel(application) {

    private val app = application as MindFlowApplication
    private val repository = app.repository
    private val dwsRepository = app.dwsRepository
    private val intelligenceRepository = app.intelligenceRepository
    private val agentRepository = app.agentRepository

    val intelligence = intelligenceRepository.state
    val agent = agentRepository.state

    fun refreshAgent() = agentRepository.refresh()

    fun createAgentRun(
        goal: String,
        autonomyMode: String,
        budget: AgentBudgetDto,
        contextRefs: List<AgentContextRefDto>,
    ) = agentRepository.createRun(goal, autonomyMode, budget, contextRefs)

    fun selectAgentRun(runId: Long) = agentRepository.selectRun(runId)

    fun selectAgentPlanVersion(runId: Long, version: Int) =
        agentRepository.selectPlanVersion(runId, version)

    fun refreshSelectedAgentRun() = agentRepository.refreshSelectedRun()

    fun cancelAgentRun(runId: Long, reason: String = "") =
        agentRepository.cancelRun(runId, reason)

    fun pauseAgentRun(runId: Long) = agentRepository.pauseRun(runId)

    fun resumeAgentRun(runId: Long) = agentRepository.resumeRun(runId)

    fun replanAgentRun(runId: Long) = agentRepository.replanRun(runId)

    fun approveAgent(id: Long, note: String = "") = agentRepository.approve(id, note)

    fun rejectAgent(id: Long, reason: String = "") = agentRepository.reject(id, reason)

    fun createAgentGrant(
        toolName: String,
        projects: List<Long>,
        workspaces: List<String>,
        maxRiskLevel: String,
        approvalMode: String,
    ) = agentRepository.createGrant(toolName, projects, workspaces, maxRiskLevel, approvalMode)

    fun updateAgentGrant(
        grantId: Long,
        enabled: Boolean? = null,
        projects: List<Long>? = null,
        workspaces: List<String>? = null,
        maxRiskLevel: String? = null,
        approvalMode: String? = null,
    ) = agentRepository.updateGrant(grantId, enabled, projects, workspaces, maxRiskLevel, approvalMode)

    fun revokeAgentGrant(grantId: Long, reason: String = "") =
        agentRepository.revokeGrant(grantId, reason)

    fun saveAgentPolicy(request: AgentPolicyUpdateRequest) =
        agentRepository.savePolicy(request)

    fun setAgentKillSwitch(enabled: Boolean, reason: String = "") =
        agentRepository.setKillSwitch(enabled, reason)

    fun clearAgentMessage() = agentRepository.clearMessage()

    fun refreshWorkbench() = intelligenceRepository.refreshWorkbench()

    fun clearWorkbenchMessage() = intelligenceRepository.clearMessage()

    fun loadInsightDetail(id: Long) = intelligenceRepository.loadInsightDetail(id)

    fun loadCandidateDetail(id: Long) = intelligenceRepository.loadCandidateDetail(id)

    fun clearIntelligenceDetail() = intelligenceRepository.clearDetail()

    fun confirmInsight(id: Long, note: String = "") =
        intelligenceRepository.confirmInsight(id, note)

    fun ignoreInsight(id: Long, note: String = "") =
        intelligenceRepository.ignoreInsight(id, note)

    fun acceptCandidate(
        id: Long,
        title: String? = null,
        description: String? = null,
        priority: String? = null,
        dueAt: String? = null,
        dueExpression: String? = null,
        duePrecision: String? = null,
        assigneeType: String? = null,
        assigneeName: String? = null,
        projectId: Long? = null,
    ) = intelligenceRepository.acceptCandidate(
        id,
        buildCandidateRequest(
            title, description, priority, dueAt, dueExpression, duePrecision,
            assigneeType, assigneeName, projectId,
        ),
    )

    fun editCandidate(
        id: Long,
        title: String? = null,
        description: String? = null,
        priority: String? = null,
        dueAt: String? = null,
        dueExpression: String? = null,
        duePrecision: String? = null,
        assigneeType: String? = null,
        assigneeName: String? = null,
        projectId: Long? = null,
    ) = intelligenceRepository.editCandidate(
        id,
        buildCandidateRequest(
            title, description, priority, dueAt, dueExpression, duePrecision,
            assigneeType, assigneeName, projectId,
        ),
    )

    private fun buildCandidateRequest(
        title: String?,
        description: String?,
        priority: String?,
        dueAt: String?,
        dueExpression: String?,
        duePrecision: String?,
        assigneeType: String?,
        assigneeName: String?,
        projectId: Long?,
    ) = TaskCandidateAcceptRequest(
        title = title?.trim()?.takeIf { it.isNotEmpty() },
        description = description,
        priority = priority?.trim()?.takeIf { it.isNotEmpty() },
        due_at = dueAt?.trim()?.takeIf { it.isNotEmpty() },
        due_expression = dueExpression?.trim()?.takeIf { it.isNotEmpty() },
        due_precision = duePrecision?.trim()?.takeIf { it.isNotEmpty() },
        assignee_type = assigneeType?.trim()?.takeIf { it.isNotEmpty() },
        assignee_name = assigneeName?.trim()?.takeIf { it.isNotEmpty() },
        project_id = projectId,
    )

    fun ignoreCandidate(id: Long, note: String = "") =
        intelligenceRepository.ignoreCandidate(id, note)

    fun triggerAnalysis(conversationId: String? = null, force: Boolean = false) =
        intelligenceRepository.triggerAnalysis(conversationId, force)

    fun retryAnalysisRun(runId: Long) = intelligenceRepository.retryAnalysisRun(runId)

    fun loadAnalysisStatus(conversationId: String) =
        intelligenceRepository.loadAnalysisStatus(conversationId)

    fun setConversationAnalysisEnabled(contextId: Long, enabled: Boolean) =
        intelligenceRepository.setConversationAnalysisEnabled(contextId, enabled)

    fun loadProjects() = intelligenceRepository.loadProjects()

    fun createProject(name: String, description: String, keywords: List<String>) =
        intelligenceRepository.createProject(name, description, keywords)

    fun clearProjectMessage() = intelligenceRepository.clearProjectMessage()

    fun loadTaskDetail(id: Long) = intelligenceRepository.loadTaskDetail(id)

    fun clearTaskDetail() = intelligenceRepository.clearTaskDetail()

    fun clearTaskMessage() = intelligenceRepository.clearTaskMessage()

    fun createBackendTask(title: String, description: String, priority: String, dueExpression: String = "") =
        intelligenceRepository.createBackendTask(title, description, priority, dueExpression)

    fun updateTaskStatus(id: Long, status: String) =
        intelligenceRepository.updateTaskStatus(id, status)

    fun completeBackendTask(id: Long) = intelligenceRepository.completeBackendTask(id)

    fun confirmBackendTask(id: Long) = intelligenceRepository.confirmBackendTask(id)

    fun loadProjectFeed(projectId: Long) = intelligenceRepository.loadProjectFeed(projectId)

    fun clearProjectFeed() = intelligenceRepository.clearProjectFeed()

    fun refreshBackendTasks() = intelligenceRepository.refreshBackendTasks()

    val dwsState = dwsRepository.state
    val dwsConversations = dwsRepository.conversations
    val dwsRecentMessages = dwsRepository.recentMessages
    val dwsPendingUploads = dwsRepository.pendingUploads
    val dwsFailedUploads = dwsRepository.failedUploads
    val dwsBlockedUploads = dwsRepository.blockedUploads
    val dwsInsights = dwsRepository.insights

    fun dwsMessages(conversationId: String): Flow<List<com.mindflow.app.data.dws.DwsMessage>> =
        dwsRepository.messages(conversationId)

    fun refreshDws() {
        viewModelScope.launch {
            dwsRepository.refreshStatus()
            dwsRepository.loadConversations()
            dwsRepository.loadInsights()
        }
    }

    fun confirmDwsInsight(id: Long) {
        viewModelScope.launch { dwsRepository.confirmInsight(id) }
    }

    fun ignoreDwsInsight(id: Long) {
        viewModelScope.launch { dwsRepository.ignoreInsight(id) }
    }

    fun setDwsConversationEnabled(conversationId: String, enabled: Boolean) {
        viewModelScope.launch { dwsRepository.setConversationEnabled(conversationId, enabled) }
    }

    fun syncDwsHistory(conversationId: String) {
        viewModelScope.launch { dwsRepository.syncHistory(conversationId) }
    }

    fun grantDwsConversation(
        conversationId: String,
        upload: Boolean = false,
        ai: Boolean = false,
        reason: String = "",
    ) {
        viewModelScope.launch {
            dwsRepository.grantConversation(conversationId, upload, ai, reason)
        }
    }

    fun updateDwsPermissions(
        conversationId: String,
        collection: Boolean,
        upload: Boolean,
        ai: Boolean,
        reason: String = "",
    ) {
        viewModelScope.launch {
            dwsRepository.updateConversationPermissions(
                conversationId, collection, upload, ai, reason,
            )
        }
    }

    fun pauseDwsConversation(conversationId: String, reason: String = "") {
        viewModelScope.launch { dwsRepository.pauseConversation(conversationId, reason) }
    }

    fun resumeDwsConversation(conversationId: String, reason: String = "") {
        viewModelScope.launch { dwsRepository.resumeConversation(conversationId, reason) }
    }

    fun revokeDwsConversation(conversationId: String, reason: String = "") {
        viewModelScope.launch { dwsRepository.revokeConversation(conversationId, reason) }
    }

    fun clearDwsAuthMessage() {
        dwsRepository.clearAuthMessage()
    }

    fun syncDwsAuthorizations() {
        viewModelScope.launch { dwsRepository.syncConversationsToBackend() }
    }

    fun startDwsRealtime() {
        val context = getApplication<Application>()
        androidx.core.content.ContextCompat.startForegroundService(
            context,
            android.content.Intent(context, com.mindflow.app.service.DwsStreamForegroundService::class.java)
                .setAction(com.mindflow.app.service.DwsStreamForegroundService.ACTION_START),
        )
    }

    fun stopDwsRealtime() {
        val context = getApplication<Application>()
        context.startService(
            android.content.Intent(context, com.mindflow.app.service.DwsStreamForegroundService::class.java)
                .setAction(com.mindflow.app.service.DwsStreamForegroundService.ACTION_STOP),
        )
    }

    fun uploadDwsPending() {
        viewModelScope.launch { dwsRepository.uploadPending() }
    }

    val tasks = repository.tasks
    val events = repository.events
    val memories = repository.memories
    val devices = repository.devices
    val projects = repository.projects
    val conversationBindings = repository.conversationBindings

    fun createProject(
        name: String,
        repoLinks: List<com.mindflow.app.data.model.RepoLink>,
        keywords: List<String>,
        active: Boolean,
    ) {
        viewModelScope.launch { repository.createProject(name, repoLinks, keywords, active) }
    }

    fun updateProject(project: com.mindflow.app.data.model.Project) {
        viewModelScope.launch { repository.updateProject(project) }
    }

    fun deleteProject(projectId: String) {
        viewModelScope.launch { repository.deleteProject(projectId) }
    }

    fun setConversationProjects(conversationId: String, projectIds: List<String>, primaryProjectId: String?) {
        viewModelScope.launch {
            repository.setConversationProjects(conversationId, projectIds, primaryProjectId)
        }
    }

    val session = repository.session
    val authBusy = repository.authBusy
    val authError = repository.authError

    val chat = repository.chat
    val chatBusy = repository.chatBusy
    val chatError = repository.chatError

    val memoryBusy = repository.memoryBusy
    val memoryError = repository.memoryError

    // ---------------------------------------------------------------
    // 登录态
    // ---------------------------------------------------------------

    fun login(username: String, password: String) {
        viewModelScope.launch { repository.login(username, password) }
    }

    fun register(
        username: String,
        email: String,
        password: String,
        passwordConfirm: String,
        displayName: String,
    ) {
        viewModelScope.launch {
            repository.register(username, email, password, passwordConfirm, displayName)
        }
    }

    fun enterLocalDemo() {
        repository.enterLocalDemo()
    }

    fun logout() {
        viewModelScope.launch { repository.logout() }
    }

    fun clearAuthError() {
        repository.clearAuthError()
    }

    // ---------------------------------------------------------------
    // AI 对话
    // ---------------------------------------------------------------

    fun sendChat(text: String) {
        viewModelScope.launch { repository.sendChat(text) }
    }

    fun loadChat() {
        viewModelScope.launch { repository.loadChat() }
    }

    // ---------------------------------------------------------------
    // 任务 / 事件（本地演示状态机）
    // ---------------------------------------------------------------

    fun approveTask(taskId: String) {
        viewModelScope.launch { repository.approveTask(taskId) }
    }

    fun rejectTask(taskId: String, reason: String) {
        viewModelScope.launch { repository.rejectTask(taskId, reason) }
    }

    fun reviewTask(taskId: String, accept: Boolean, note: String = "") {
        viewModelScope.launch { repository.reviewTask(taskId, accept, note) }
    }

    fun cancelTask(taskId: String) {
        viewModelScope.launch { repository.cancelTask(taskId) }
    }

    fun retryTask(taskId: String) {
        viewModelScope.launch { repository.retryTask(taskId) }
    }

    fun addTask(
        title: String,
        description: String = "",
        project: com.mindflow.app.data.model.Project? = null,
        priority: com.mindflow.app.data.model.Priority = com.mindflow.app.data.model.Priority.P2,
        dueAt: String? = null,
        onCreated: (String) -> Unit,
    ) {
        viewModelScope.launch {
            val id = repository.addTask(title, description, project, priority, dueAt)
            onCreated(id)
        }
    }

    fun convertEvent(eventId: String, onCreated: (String) -> Unit) {
        viewModelScope.launch {
            repository.convertEvent(eventId)?.let(onCreated)
        }
    }

    fun mergeEvent(eventId: String) {
        viewModelScope.launch { repository.mergeEvent(eventId) }
    }

    fun ignoreEvent(eventId: String) {
        viewModelScope.launch { repository.ignoreEvent(eventId) }
    }

    // ---------------------------------------------------------------
    // 记忆
    // ---------------------------------------------------------------

    fun addMemory(content: String, category: MemoryCategory) {
        viewModelScope.launch { repository.addMemory(content, category) }
    }

    fun deleteMemory(memoryId: String) {
        viewModelScope.launch { repository.deleteMemory(memoryId) }
    }

    fun refreshFromServer() {
        viewModelScope.launch { repository.refreshFromServer() }
    }
}
