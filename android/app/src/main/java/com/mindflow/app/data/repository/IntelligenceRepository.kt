package com.mindflow.app.data.repository

import com.mindflow.app.data.remote.ApiErrors
import com.mindflow.app.data.remote.MindFlowApis
import com.mindflow.app.data.remote.dto.AIInsightDto
import com.mindflow.app.data.remote.dto.AnalysisContextUpdateRequest
import com.mindflow.app.data.remote.dto.AnalysisStatusDto
import com.mindflow.app.data.remote.dto.AnalysisTriggerRequest
import com.mindflow.app.data.remote.dto.BackendProjectDto
import com.mindflow.app.data.remote.dto.BackendTaskDto
import com.mindflow.app.data.remote.dto.EvidenceMessageDto
import com.mindflow.app.data.remote.dto.NoteRequest
import com.mindflow.app.data.remote.dto.ProjectCreateRequest
import com.mindflow.app.data.remote.dto.ProjectFeedDto
import com.mindflow.app.data.remote.dto.TaskCreateRequest
import com.mindflow.app.data.remote.dto.TaskUpdateRequest
import com.mindflow.app.data.remote.dto.TaskCandidateAcceptRequest
import com.mindflow.app.data.remote.dto.TaskCandidateDto
import com.mindflow.app.data.remote.dto.WorkbenchOverviewDto
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

data class IntelligenceUiState(
    val loading: Boolean = false,
    val refreshing: Boolean = false,
    val error: String? = null,
    val overview: WorkbenchOverviewDto? = null,
    val actionBusy: Boolean = false,
    val activeActionId: Long? = null,
    val message: String? = null,
    val detailLoading: Boolean = false,
    val selectedCandidate: TaskCandidateDto? = null,
    val selectedInsight: AIInsightDto? = null,
    val projects: List<BackendProjectDto> = emptyList(),
    val projectsLoading: Boolean = false,
    val projectsError: String? = null,
    val projectActionBusy: Boolean = false,
    val projectMessage: String? = null,
    val selectedProjectFeed: ProjectFeedDto? = null,
    val analysisStatus: AnalysisStatusDto? = null,
    val backendTasks: List<BackendTaskDto> = emptyList(),
    val tasksLoading: Boolean = false,
    val tasksError: String? = null,
    val taskActionBusy: Boolean = false,
    val taskMessage: String? = null,
    val selectedTaskDetail: BackendTaskDto? = null,
    val selectedTaskEvidence: List<EvidenceMessageDto> = emptyList(),
    val taskDetailLoading: Boolean = false,
    val taskDetailError: String? = null,
)

/**
 * Repository for M7 backend AI intelligence results.
 *
 * All data is read from the real backend; errors are surfaced as-is and no
 * placeholder/sample records are manufactured when the backend is empty.
 */
class IntelligenceRepository(
    private val api: MindFlowApis?,
) {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)

    private val _state = MutableStateFlow(IntelligenceUiState())
    val state: StateFlow<IntelligenceUiState> = _state.asStateFlow()

    fun refreshWorkbench() {
        if (_state.value.loading || _state.value.refreshing) return
        scope.launch { refreshInternal() }
    }

    private suspend fun refreshInternal() {
        val apis = api ?: return
        val hasData = _state.value.overview != null
        _state.update {
            it.copy(
                loading = !hasData,
                refreshing = hasData,
                error = null,
            )
        }
        try {
            val overview = apis.intelligence.overview()
            _state.update {
                it.copy(overview = overview, error = null, loading = false, refreshing = false)
            }
        } catch (exc: CancellationException) {
            throw exc
        } catch (exc: Exception) {
            _state.update {
                it.copy(error = ApiErrors.message(exc), loading = false, refreshing = false)
            }
        }
    }

    fun loadCandidateDetail(id: Long) {
        scope.launch {
            val apis = api ?: return@launch
            _state.update { it.copy(detailLoading = true, error = null) }
            try {
                val detail = apis.intelligence.taskCandidateDetail(id)
                _state.update { it.copy(selectedCandidate = detail, detailLoading = false) }
            } catch (exc: CancellationException) {
                throw exc
            } catch (exc: Exception) {
                _state.update { it.copy(error = ApiErrors.message(exc), detailLoading = false) }
            }
        }
    }

    fun loadInsightDetail(id: Long) {
        scope.launch {
            val apis = api ?: return@launch
            _state.update { it.copy(detailLoading = true, error = null) }
            try {
                val detail = apis.intelligence.insightDetail(id)
                _state.update { it.copy(selectedInsight = detail, detailLoading = false) }
            } catch (exc: CancellationException) {
                throw exc
            } catch (exc: Exception) {
                _state.update { it.copy(error = ApiErrors.message(exc), detailLoading = false) }
            }
        }
    }

    fun clearDetail() {
        _state.update {
            it.copy(selectedCandidate = null, selectedInsight = null, detailLoading = false)
        }
    }

    fun clearMessage() {
        _state.update { it.copy(message = null, error = null) }
    }

    fun confirmInsight(id: Long, note: String = "") {
        runAction(id, successMessage = "已确认该信息") { apis ->
            val updated = apis.intelligence.confirmInsight(id, NoteRequest(note.trim()))
            _state.update {
                it.copy(selectedInsight = if (it.selectedInsight?.id == id) updated else it.selectedInsight)
            }
        }
    }

    fun ignoreInsight(id: Long, note: String = "") {
        runAction(id, successMessage = "已忽略该信息") { apis ->
            val updated = apis.intelligence.ignoreInsight(id, NoteRequest(note.trim()))
            _state.update {
                it.copy(selectedInsight = if (it.selectedInsight?.id == id) updated else it.selectedInsight)
            }
        }
    }

    fun acceptCandidate(
        id: Long,
        request: TaskCandidateAcceptRequest = TaskCandidateAcceptRequest(),
    ) {
        runAction(id, successMessage = "已采纳并同步到任务") { apis ->
            val response = apis.intelligence.acceptTaskCandidate(id, request)
            _state.update {
                it.copy(
                    selectedCandidate = if (it.selectedCandidate?.id == id) response.candidate else it.selectedCandidate,
                    message = "已创建/更新任务：${response.task.title}",
                )
            }
            loadBackendTasksInternal(apis)
        }
    }

    fun editCandidate(id: Long, request: TaskCandidateAcceptRequest) {
        runAction(id, successMessage = "已保存候选修改") { apis ->
            val updated = apis.intelligence.editTaskCandidate(id, request)
            _state.update {
                it.copy(selectedCandidate = if (it.selectedCandidate?.id == id) updated else it.selectedCandidate)
            }
        }
    }

    fun ignoreCandidate(id: Long, note: String = "") {
        runAction(id, successMessage = "已忽略该任务候选") { apis ->
            val updated = apis.intelligence.ignoreTaskCandidate(id, NoteRequest(note.trim()))
            _state.update {
                it.copy(selectedCandidate = if (it.selectedCandidate?.id == id) updated else it.selectedCandidate)
            }
        }
    }

    private fun runAction(
        id: Long,
        successMessage: String,
        action: suspend (MindFlowApis) -> Unit,
    ) {
        val current = _state.value
        if (current.actionBusy) return
        val apis = api ?: return
        _state.update {
            it.copy(actionBusy = true, activeActionId = id, message = null, error = null)
        }
        scope.launch {
            try {
                action(apis)
                if (_state.value.message == null) {
                    _state.update { it.copy(message = successMessage) }
                }
                val overview = apis.intelligence.overview()
                _state.update { it.copy(overview = overview, error = null) }
            } catch (exc: CancellationException) {
                throw exc
            } catch (exc: Exception) {
                _state.update { it.copy(error = ApiErrors.message(exc)) }
            } finally {
                _state.update {
                    it.copy(actionBusy = false, activeActionId = null)
                }
            }
        }
    }

    fun triggerAnalysis(conversationId: String? = null, force: Boolean = false) {
        if (_state.value.actionBusy) return
        val apis = api ?: return
        _state.update { it.copy(actionBusy = true, message = null, error = null) }
        scope.launch {
            try {
                val response = apis.intelligence.triggerAnalysis(
                    AnalysisTriggerRequest(
                        conversation_id = conversationId?.trim()?.takeIf { it.isNotEmpty() },
                        force = force,
                    )
                )
                val text = if (response.scheduled > 0) {
                    "已提交 ${response.scheduled} 个分析任务"
                } else {
                    "没有待分析的新消息"
                }
                _state.update { it.copy(message = text) }
                val overview = apis.intelligence.overview()
                _state.update { it.copy(overview = overview, error = null) }
                if (!conversationId.isNullOrBlank()) {
                    val status = apis.intelligence.analysisStatus(conversationId.trim())
                    _state.update { it.copy(analysisStatus = status) }
                }
            } catch (exc: CancellationException) {
                throw exc
            } catch (exc: Exception) {
                _state.update { it.copy(error = ApiErrors.message(exc)) }
            } finally {
                _state.update { it.copy(actionBusy = false) }
            }
        }
    }

    fun retryAnalysisRun(runId: Long) {
        if (_state.value.actionBusy) return
        val apis = api ?: return
        _state.update { it.copy(actionBusy = true, message = null, error = null) }
        scope.launch {
            try {
                apis.intelligence.retryAnalysisRun(runId)
                _state.update { it.copy(message = "分析任务已重新排队") }
                val overview = apis.intelligence.overview()
                _state.update { it.copy(overview = overview, error = null) }
            } catch (exc: CancellationException) {
                throw exc
            } catch (exc: Exception) {
                _state.update { it.copy(error = ApiErrors.message(exc)) }
            } finally {
                _state.update { it.copy(actionBusy = false) }
            }
        }
    }

    fun loadAnalysisStatus(conversationId: String) {
        val apis = api ?: return
        val id = conversationId.trim()
        if (id.isEmpty()) return
        scope.launch {
            try {
                val status = apis.intelligence.analysisStatus(id)
                _state.update { it.copy(analysisStatus = status) }
            } catch (exc: CancellationException) {
                throw exc
            } catch (exc: Exception) {
                _state.update { it.copy(error = ApiErrors.message(exc)) }
            }
        }
    }

    fun setConversationAnalysisEnabled(contextId: Long, enabled: Boolean) {
        if (_state.value.actionBusy) return
        val apis = api ?: return
        _state.update { it.copy(actionBusy = true, error = null, message = null) }
        scope.launch {
            try {
                val updated = apis.intelligence.updateAnalysisContext(
                    contextId,
                    AnalysisContextUpdateRequest(enabled),
                )
                _state.update {
                    val status = it.analysisStatus
                    it.copy(
                        analysisStatus = status?.copy(context = updated),
                        message = if (enabled) "已开启该会话分析" else "已排除该会话",
                    )
                }
            } catch (exc: CancellationException) {
                throw exc
            } catch (exc: Exception) {
                _state.update { it.copy(error = ApiErrors.message(exc)) }
            } finally {
                _state.update { it.copy(actionBusy = false) }
            }
        }
    }

    fun loadProjects() {
        val apis = api ?: return
        if (_state.value.projectsLoading) return
        scope.launch { loadProjectsInternal(apis) }
    }

    private suspend fun loadProjectsInternal(apis: MindFlowApis) {
        _state.update { it.copy(projectsLoading = true, projectsError = null) }
        try {
            val page = apis.intelligence.projects()
            _state.update {
                it.copy(projects = page.results, projectsLoading = false, projectsError = null)
            }
        } catch (exc: CancellationException) {
            throw exc
        } catch (exc: Exception) {
            _state.update {
                it.copy(projectsLoading = false, projectsError = ApiErrors.message(exc))
            }
        }
    }

    fun createProject(name: String, description: String, keywords: List<String>) {
        if (_state.value.projectActionBusy) return
        val apis = api ?: return
        val trimmed = name.trim()
        if (trimmed.isEmpty()) {
            _state.update { it.copy(projectsError = "项目名称不能为空") }
            return
        }
        _state.update {
            it.copy(projectActionBusy = true, projectsError = null, projectMessage = null)
        }
        scope.launch {
            try {
                val created = apis.intelligence.createProject(
                    ProjectCreateRequest(
                        name = trimmed,
                        description = description.trim(),
                        keywords = keywords.map { it.trim() }.filter { it.isNotEmpty() },
                    )
                )
                _state.update { it.copy(projectMessage = "已创建项目：${created.name}") }
                loadProjectsInternal(apis)
            } catch (exc: CancellationException) {
                throw exc
            } catch (exc: Exception) {
                _state.update {
                    it.copy(projectsError = ApiErrors.message(exc), projectActionBusy = false)
                }
                return@launch
            }
            _state.update { it.copy(projectActionBusy = false) }
        }
    }

    fun clearProjectMessage() {
        _state.update { it.copy(projectMessage = null, projectsError = null) }
    }

    fun loadProjectFeed(projectId: Long) {
        val apis = api ?: return
        scope.launch {
            _state.update { it.copy(detailLoading = true, error = null) }
            try {
                val feed = apis.intelligence.projectFeed(projectId)
                _state.update { it.copy(selectedProjectFeed = feed, detailLoading = false) }
            } catch (exc: CancellationException) {
                throw exc
            } catch (exc: Exception) {
                _state.update { it.copy(error = ApiErrors.message(exc), detailLoading = false) }
            }
        }
    }

    fun clearProjectFeed() {
        _state.update { it.copy(selectedProjectFeed = null) }
    }

    fun clearTaskMessage() {
        _state.update { it.copy(taskMessage = null, tasksError = null) }
    }

    fun loadTaskDetail(id: Long) {
        val apis = api ?: return
        scope.launch {
            _state.update {
                it.copy(taskDetailLoading = true, taskDetailError = null, selectedTaskDetail = null, selectedTaskEvidence = emptyList())
            }
            try {
                val detail = apis.intelligence.taskDetail(id)
                val evidence = runCatching { apis.intelligence.taskEvidence(id).messages }
                    .getOrDefault(emptyList())
                _state.update {
                    it.copy(
                        selectedTaskDetail = detail,
                        selectedTaskEvidence = evidence,
                        taskDetailLoading = false,
                    )
                }
            } catch (exc: CancellationException) {
                throw exc
            } catch (exc: Exception) {
                _state.update {
                    it.copy(
                        taskDetailLoading = false,
                        taskDetailError = ApiErrors.message(exc),
                    )
                }
            }
        }
    }

    fun clearTaskDetail() {
        _state.update {
            it.copy(
                selectedTaskDetail = null,
                selectedTaskEvidence = emptyList(),
                taskDetailLoading = false,
                taskDetailError = null,
            )
        }
    }

    fun createBackendTask(
        title: String,
        description: String,
        priority: String,
        dueExpression: String = "",
    ) {
        val trimmed = title.trim()
        if (trimmed.isEmpty()) {
            _state.update { it.copy(tasksError = "任务标题不能为空") }
            return
        }
        runTaskAction(successMessage = "已创建任务") { apis ->
            apis.intelligence.createTask(
                TaskCreateRequest(
                    title = trimmed,
                    description = description.trim(),
                    priority = priority,
                    due_expression = dueExpression.trim(),
                )
            )
        }
    }

    fun updateTaskStatus(id: Long, status: String) {
        runTaskAction(successMessage = "任务状态已更新") { apis ->
            apis.intelligence.updateTask(id, TaskUpdateRequest(status = status))
        }
    }

    fun completeBackendTask(id: Long) {
        runTaskAction(successMessage = "任务已完成") { apis ->
            apis.intelligence.completeTask(id)
        }
    }

    fun confirmBackendTask(id: Long) {
        runTaskAction(successMessage = "任务已确认") { apis ->
            apis.intelligence.confirmTask(id)
        }
    }

    private fun runTaskAction(
        successMessage: String,
        action: suspend (MindFlowApis) -> BackendTaskDto,
    ) {
        if (_state.value.taskActionBusy) return
        val apis = api ?: return
        _state.update {
            it.copy(taskActionBusy = true, taskMessage = null, tasksError = null)
        }
        scope.launch {
            try {
                val task = action(apis)
                _state.update {
                    it.copy(
                        selectedTaskDetail = if (it.selectedTaskDetail?.id == task.id) task else it.selectedTaskDetail,
                        taskMessage = successMessage,
                    )
                }
                loadBackendTasksInternal(apis)
            } catch (exc: CancellationException) {
                throw exc
            } catch (exc: Exception) {
                _state.update { it.copy(tasksError = ApiErrors.message(exc)) }
            } finally {
                _state.update { it.copy(taskActionBusy = false) }
            }
        }
    }

    fun refreshBackendTasks() {
        val apis = api ?: return
        if (_state.value.tasksLoading) return
        scope.launch { loadBackendTasksInternal(apis) }
    }

    private suspend fun loadBackendTasksInternal(apis: MindFlowApis) {
        _state.update { it.copy(tasksLoading = true, tasksError = null) }
        try {
            val page = apis.intelligence.tasks()
            _state.update {
                it.copy(backendTasks = page.results, tasksLoading = false, tasksError = null)
            }
        } catch (exc: CancellationException) {
            throw exc
        } catch (exc: Exception) {
            _state.update {
                it.copy(tasksLoading = false, tasksError = ApiErrors.message(exc))
            }
        }
    }
}
