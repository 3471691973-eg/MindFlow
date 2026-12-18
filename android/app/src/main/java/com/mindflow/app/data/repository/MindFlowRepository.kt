package com.mindflow.app.data.repository

import com.mindflow.app.data.local.CachedItemDao
import com.mindflow.app.data.local.CachedItemEntity
import com.mindflow.app.data.mock.MockData
import com.mindflow.app.data.model.*
import com.mindflow.app.data.remote.ApiErrors
import com.mindflow.app.data.remote.MindFlowApis
import com.mindflow.app.data.remote.dto.ChatRequest
import com.mindflow.app.data.remote.dto.ConversationCreateRequest
import com.mindflow.app.data.remote.dto.LoginRequest
import com.mindflow.app.data.remote.dto.MemoryEntryCreateRequest
import com.mindflow.app.data.remote.dto.MemoryEntryDto
import com.mindflow.app.data.remote.dto.MessageDto
import com.mindflow.app.data.remote.dto.RefreshRequest
import com.mindflow.app.data.remote.dto.RegisterRequest
import com.mindflow.app.data.remote.dto.UserDto
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.serialization.json.Json
import retrofit2.HttpException
import java.time.Duration
import java.time.Instant
import java.util.UUID

/**
 * 离线优先的数据仓库：
 * 1. 任务 / 事件仍使用本地演示数据与 Room 缓存（后端尚未实现对应接口）；
 * 2. 登录态、AI 对话、长期记忆走后端真实接口，失败时如实返回错误，
 *    不伪造服务端结果；
 * 3. 审批 / 驳回 / 审核仍是本地演示状态机，等后端任务接口落地后再接入。
 */
class MindFlowRepository(
    private val dao: CachedItemDao,
    private val api: MindFlowApis? = null,
) {

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private val json = Json {
        ignoreUnknownKeys = true
        encodeDefaults = true
        explicitNulls = false
    }

    private val _tasks = MutableStateFlow(MockData.tasks)
    private val _events = MutableStateFlow(MockData.events)
    private val _memories = MutableStateFlow<List<MemoryItem>>(emptyList())
    private val _devices = MutableStateFlow(MockData.devices)
    private val _projects = MutableStateFlow(defaultProjects())
    private val _conversationBindings = MutableStateFlow<List<ConversationProjectBinding>>(emptyList())

    private val _session = MutableStateFlow<SessionState>(SessionState.Checking)
    private val _authBusy = MutableStateFlow(false)
    private val _authError = MutableStateFlow<String?>(null)

    private val _chat = MutableStateFlow<List<ChatMessage>>(emptyList())
    private val _chatBusy = MutableStateFlow(false)
    private val _chatError = MutableStateFlow<String?>(null)

    private val _memoryBusy = MutableStateFlow(false)
    private val _memoryError = MutableStateFlow<String?>(null)

    @Volatile
    private var conversationId: Long? = null

    // 本地体验模式：不访问任何后端接口，仅用于未启动后端时预览界面与本地演示数据。
    @Volatile
    private var localDemo = false

    val tasks: StateFlow<List<Task>> = _tasks.asStateFlow()
    val events: StateFlow<List<EventItem>> = _events.asStateFlow()
    val memories: StateFlow<List<MemoryItem>> = _memories.asStateFlow()
    val devices: StateFlow<List<DeviceInfo>> = _devices.asStateFlow()
    val projects: StateFlow<List<Project>> = _projects.asStateFlow()
    val conversationBindings: StateFlow<List<ConversationProjectBinding>> =
        _conversationBindings.asStateFlow()

    val session: StateFlow<SessionState> = _session.asStateFlow()
    val authBusy: StateFlow<Boolean> = _authBusy.asStateFlow()
    val authError: StateFlow<String?> = _authError.asStateFlow()

    val chat: StateFlow<List<ChatMessage>> = _chat.asStateFlow()
    val chatBusy: StateFlow<Boolean> = _chatBusy.asStateFlow()
    val chatError: StateFlow<String?> = _chatError.asStateFlow()

    val memoryBusy: StateFlow<Boolean> = _memoryBusy.asStateFlow()
    val memoryError: StateFlow<String?> = _memoryError.asStateFlow()

    init {
        scope.launch {
            try {
                restoreCache()
            } catch (exc: CancellationException) {
                throw exc
            } catch (_: Exception) {
                // 缓存损坏不应阻塞登录态恢复。
            }
            bootstrapSession()
            while (isActive) {
                delay(TICK_MILLIS)
                tickExecutions()
            }
        }
    }

    private suspend fun restoreCache() {
        val cachedTasks = dao.getByKind(KIND_TASK).mapNotNull { row ->
            runCatching { json.decodeFromString(Task.serializer(), row.payload) }.getOrNull()
        }
        if (cachedTasks.isNotEmpty()) {
            _tasks.value = cachedTasks
        } else {
            persistTasks()
        }

        val cachedEvents = dao.getByKind(KIND_EVENT).mapNotNull { row ->
            runCatching { json.decodeFromString(EventItem.serializer(), row.payload) }.getOrNull()
        }
        if (cachedEvents.isNotEmpty()) {
            _events.value = cachedEvents
        } else {
            persistEvents()
        }

        val cachedProjects = dao.getByKind(KIND_PROJECT).mapNotNull { row ->
            runCatching { json.decodeFromString(Project.serializer(), row.payload) }.getOrNull()
        }
        if (cachedProjects.isNotEmpty()) {
            _projects.value = cachedProjects.map { project ->
                val links = project.links
                project.copy(
                    repos = links.map { it.repo },
                    repoLinks = links,
                )
            }
        } else {
            persistProjects()
        }

        val cachedBindings = dao.getByKind(KIND_BINDING).mapNotNull { row ->
            runCatching {
                json.decodeFromString(ConversationProjectBinding.serializer(), row.payload)
            }.getOrNull()
        }
        _conversationBindings.value = cachedBindings
    }

    // ---------------------------------------------------------------
    // 项目与会话项目绑定（当前为本地数据，后端项目接口尚未接入）
    // ---------------------------------------------------------------

    suspend fun createProject(
        name: String,
        repoLinks: List<RepoLink>,
        keywords: List<String>,
        active: Boolean,
    ) {
        val trimmed = name.trim()
        if (trimmed.isEmpty()) return
        val validLinks = repoLinks
            .map { RepoLink(it.repo.trim(), it.branch.trim()) }
            .filter { it.repo.isNotEmpty() }
            .distinctBy { it.repo }
        val project = Project(
            id = "proj-${UUID.randomUUID().toString().take(8)}",
            name = trimmed,
            repo = validLinks.firstOrNull()?.repo.orEmpty(),
            stack = keywords.take(3),
            branch = validLinks.firstOrNull()?.branch.orEmpty(),
            progress = 0,
            lastWorked = nowIso(),
            keywords = keywords,
            repos = validLinks.map { it.repo },
            repoLinks = validLinks,
            active = active,
        )
        _projects.update { listOf(project) + it }
        persistProjects()
    }

    suspend fun updateProject(updated: Project) {
        if (updated.name.isBlank()) return
        _projects.update { list ->
            list.map { if (it.id == updated.id) updated else it }
        }
        persistProjects()
    }

    suspend fun deleteProject(projectId: String) {
        _projects.update { list -> list.filterNot { it.id == projectId } }
        _conversationBindings.update { bindings ->
            bindings.mapNotNull { binding ->
                val remaining = binding.projectIds.filterNot { it == projectId }
                when {
                    remaining.isEmpty() -> null
                    remaining == binding.projectIds -> binding
                    else -> binding.copy(
                        projectIds = remaining,
                        primaryProjectId = binding.primaryProjectId
                            ?.takeIf { it != projectId }
                            ?: remaining.firstOrNull(),
                    )
                }
            }
        }
        persistProjects()
        persistBindings()
    }

    suspend fun setConversationProjects(
        conversationId: String,
        projectIds: List<String>,
        primaryProjectId: String?,
    ) {
        val validIds = projectIds.distinct().filter { id -> _projects.value.any { it.id == id } }
        val primary = primaryProjectId?.takeIf { it in validIds } ?: validIds.firstOrNull()
        _conversationBindings.update { bindings ->
            val others = bindings.filterNot { it.conversationId == conversationId }
            if (validIds.isEmpty()) {
                others
            } else {
                others + ConversationProjectBinding(
                    conversationId = conversationId,
                    projectIds = validIds,
                    primaryProjectId = primary,
                )
            }
        }
        persistBindings()
    }

    // ---------------------------------------------------------------
    // 登录态
    // ---------------------------------------------------------------

    private suspend fun bootstrapSession() {
        val apis = api
        if (apis == null || apis.tokenStore.refreshToken().isNullOrBlank()) {
            _session.value = SessionState.LoggedOut
            return
        }
        try {
            val user = apis.auth.me()
            enterSession(apis, user)
        } catch (exc: CancellationException) {
            throw exc
        } catch (exc: Exception) {
            // 仅在令牌确实无效时清除；网络不可用不应销毁本机凭据。
            if (exc is HttpException && (exc.code() == 401 || exc.code() == 403)) {
                apis.tokenStore.clearTokens()
            }
            _session.value = SessionState.LoggedOut
        }
    }

    private suspend fun enterSession(apis: MindFlowApis, user: UserDto) {
        _session.value = SessionState.LoggedIn(user.toProfile())
        conversationId = apis.tokenStore.conversationId()
        loadMemories()
        if (conversationId != null) {
            loadChat()
        }
    }

    /**
     * 本地体验入口：跳过登录接口，直接进入带本地演示数据的会话。
     * 不写入任何令牌，重启应用后回到登录页；不冒充真实登录结果。
     */
    fun enterLocalDemo() {
        localDemo = true
        _authError.value = null
        _chatError.value = null
        _memoryError.value = null
        _session.value = SessionState.LoggedIn(
            UserProfile(
                id = 0L,
                username = "local",
                displayName = "本地体验",
                email = null,
                timezone = "Asia/Shanghai",
            ),
        )
    }

    suspend fun login(username: String, password: String) {
        val apis = api ?: return
        if (_authBusy.value) return
        localDemo = false
        _authBusy.value = true
        _authError.value = null
        try {
            val response = apis.auth.login(LoginRequest(username.trim(), password))
            apis.tokenStore.saveTokens(response.access, response.refresh)
            enterSession(apis, response.user)
        } catch (exc: CancellationException) {
            throw exc
        } catch (exc: Exception) {
            _authError.value = ApiErrors.message(exc)
        } finally {
            _authBusy.value = false
        }
    }

    suspend fun register(
        username: String,
        email: String,
        password: String,
        passwordConfirm: String,
        displayName: String,
    ) {
        val apis = api ?: return
        if (_authBusy.value) return
        localDemo = false
        _authBusy.value = true
        _authError.value = null
        try {
            val response = apis.auth.register(
                RegisterRequest(
                    username = username.trim(),
                    email = email.trim().takeIf { it.isNotEmpty() },
                    password = password,
                    password_confirm = passwordConfirm,
                    display_name = displayName.trim().takeIf { it.isNotEmpty() },
                ),
            )
            apis.tokenStore.saveTokens(response.access, response.refresh)
            enterSession(apis, response.user)
        } catch (exc: CancellationException) {
            throw exc
        } catch (exc: Exception) {
            _authError.value = ApiErrors.message(exc)
        } finally {
            _authBusy.value = false
        }
    }

    suspend fun logout() {
        val apis = api
        val refresh = apis?.tokenStore?.refreshToken()
        localDemo = false

        // 先清本机状态，避免后端不可达时把用户卡在退出流程里。
        apis?.tokenStore?.clearTokens()
        conversationId = null
        _chat.value = emptyList()
        _memories.value = emptyList()
        _authError.value = null
        _chatError.value = null
        _memoryError.value = null
        _session.value = SessionState.LoggedOut

        if (apis != null && !refresh.isNullOrBlank()) {
            scope.launch {
                try {
                    apis.auth.logout(RefreshRequest(refresh))
                } catch (_: Exception) {
                    // 即使服务端吊销失败，本机令牌也已经清除。
                }
            }
        }
    }

    fun clearAuthError() {
        _authError.value = null
    }

    /**
     * 401 在刷新失败后仍会冒泡到这里；此时令牌已不可用，必须回到登录页，
     * 否则用户会停留在所有请求都 401 的界面。
     */
    private fun invalidateSessionIfUnauthorized(exc: Exception) {
        if (exc !is HttpException || exc.code() != 401) return
        api?.tokenStore?.clearTokens()
        conversationId = null
        _chat.value = emptyList()
        _memories.value = emptyList()
        _session.value = SessionState.LoggedOut
    }

    // ---------------------------------------------------------------
    // AI 对话
    // ---------------------------------------------------------------

    suspend fun loadChat() {
        if (localDemo) return
        val apis = api ?: return
        val id = conversationId ?: return
        _chatError.value = null
        try {
            val page = apis.ai.messages(id)
            _chat.value = page.results
                .filter { it.role == ROLE_USER || it.role == ROLE_ASSISTANT }
                .map { it.toChatMessage() }
        } catch (exc: CancellationException) {
            throw exc
        } catch (exc: Exception) {
            if (exc is HttpException && exc.code() == 404) {
                conversationId = null
                apis.tokenStore.saveConversationId(null)
            } else {
                invalidateSessionIfUnauthorized(exc)
                _chatError.value = ApiErrors.message(exc)
            }
        }
    }

    suspend fun sendChat(text: String) {
        val apis = api ?: return
        val content = text.trim()
        if (content.isEmpty() || _chatBusy.value) return

        if (localDemo) {
            // 本地体验模式：不请求后端，只回显并明确提示未连接模型。
            _chat.update { messages ->
                messages + ChatMessage(
                    id = "local-${System.nanoTime()}",
                    fromUser = true,
                    text = content,
                ) + ChatMessage(
                    id = "local-reply-${System.nanoTime()}",
                    fromUser = false,
                    text = "当前是本地体验模式，没有连接 MindFlow 后端，AI 回复暂不可用。",
                )
            }
            return
        }

        _chatBusy.value = true
        _chatError.value = null
        val optimisticId = "local-${System.nanoTime()}"
        _chat.update { it + ChatMessage(optimisticId, fromUser = true, text = content) }

        try {
            val id = ensureConversation(apis)
            val response = apis.ai.send(
                id,
                ChatRequest(
                    content = content,
                    client_message_id = UUID.randomUUID().toString(),
                ),
            )
            _chat.update { messages ->
                val replaced = messages.map { message ->
                    if (message.id == optimisticId) {
                        message.copy(id = response.user_message.id.toString(), text = response.user_message.content)
                    } else {
                        message
                    }
                }
                val assistant = response.assistant_message
                if (assistant == null) replaced else replaced + assistant.toChatMessage()
            }
            when {
                response.assistant_message == null ->
                    _chatError.value = "模型没有返回内容，请稍后重试"

                response.assistant_message.status == "failed" ->
                    _chatError.value = "模型调用失败：${response.assistant_message.error_code ?: "未知原因"}"
            }
        } catch (exc: CancellationException) {
            throw exc
        } catch (exc: Exception) {
            _chat.update { messages ->
                messages.map { message ->
                    if (message.id == optimisticId) message.copy(failed = true) else message
                }
            }
            invalidateSessionIfUnauthorized(exc)
            _chatError.value = ApiErrors.message(exc)
        } finally {
            _chatBusy.value = false
        }
    }

    private suspend fun ensureConversation(apis: MindFlowApis): Long {
        conversationId?.let { return it }
        val created = apis.ai.createConversation(ConversationCreateRequest())
        conversationId = created.id
        apis.tokenStore.saveConversationId(created.id)
        return created.id
    }

    // ---------------------------------------------------------------
    // 长期记忆
    // ---------------------------------------------------------------

    suspend fun loadMemories() {
        if (localDemo) return
        val apis = api ?: return
        _memoryBusy.value = true
        _memoryError.value = null
        try {
            _memories.value = apis.memory.entries().results.map { it.toMemoryItem() }
        } catch (exc: CancellationException) {
            throw exc
        } catch (exc: Exception) {
            invalidateSessionIfUnauthorized(exc)
            _memoryError.value = ApiErrors.message(exc)
        } finally {
            _memoryBusy.value = false
        }
    }

    suspend fun addMemory(text: String, category: MemoryCategory) {
        val apis = api ?: return
        val content = text.trim()
        if (content.isEmpty()) return
        if (localDemo) {
            _memoryError.value = "本地体验模式未连接后端，暂不可保存记忆"
            return
        }
        _memoryBusy.value = true
        _memoryError.value = null
        try {
            val created = apis.memory.createEntry(
                MemoryEntryCreateRequest(text = content, category = category.wire),
            )
            _memories.update { list ->
                val mapped = created.toMemoryItem()
                listOf(mapped) + list.filterNot { it.id == mapped.id }
            }
        } catch (exc: CancellationException) {
            throw exc
        } catch (exc: Exception) {
            invalidateSessionIfUnauthorized(exc)
            _memoryError.value = ApiErrors.message(exc)
        } finally {
            _memoryBusy.value = false
        }
    }

    suspend fun deleteMemory(memoryId: String) {
        val apis = api ?: return
        if (localDemo) {
            _memoryError.value = "本地体验模式未连接后端，暂不可删除记忆"
            return
        }
        val numericId = memoryId.toLongOrNull()
        if (numericId == null) {
            _memories.update { list -> list.filterNot { it.id == memoryId } }
            return
        }
        _memoryBusy.value = true
        _memoryError.value = null
        try {
            apis.memory.deleteEntry(numericId)
            _memories.update { list -> list.filterNot { it.id == memoryId } }
        } catch (exc: CancellationException) {
            throw exc
        } catch (exc: Exception) {
            invalidateSessionIfUnauthorized(exc)
            _memoryError.value = ApiErrors.message(exc)
        } finally {
            _memoryBusy.value = false
        }
    }

    // ---------------------------------------------------------------
    // 用户决策（本地演示状态机）
    // ---------------------------------------------------------------

    suspend fun approveTask(taskId: String) {
        val now = nowIso()
        _tasks.update { list ->
            list.map { task ->
                if (task.id != taskId || task.status != TaskStatus.WAITING_CONFIRMATION) {
                    task
                } else {
                    val execution = task.execution ?: newExecution(task)
                    task.copy(
                        status = TaskStatus.RUNNING,
                        updatedAt = now,
                        execution = execution.copy(
                            progress = 4,
                            startedAt = now,
                            finishedAt = null,
                            logs = listOf(
                                ExecutionLog(now, "cmd", "\$ git worktree add ${execution.workspace}"),
                                ExecutionLog(now, "success", "✓ 工作区已隔离，仅挂载授权仓库"),
                                ExecutionLog(now, "info", "正在执行已授权的操作…"),
                            ),
                        ),
                        plan = task.plan.mapIndexed { index, step ->
                            if (index == 0) step.copy(status = "running") else step
                        },
                        timeline = task.timeline + newTimeline(
                            actor = "林深",
                            action = "确认任务计划与权限",
                            detail = "已授权工作区写入、白名单命令与测试运行；未授权 push / 部署",
                            tone = "success",
                        ),
                    )
                }
            }
        }
        persistTasks()
    }

    suspend fun rejectTask(taskId: String, reason: String) {
        val now = nowIso()
        _tasks.update { list ->
            list.map { task ->
                if (task.id != taskId || task.status != TaskStatus.WAITING_CONFIRMATION) {
                    task
                } else {
                    task.copy(
                        status = TaskStatus.CANCELLED,
                        updatedAt = now,
                        approvalNote = reason,
                        timeline = task.timeline + newTimeline(
                            actor = "林深",
                            action = "拒绝授权",
                            detail = reason.ifBlank { "未说明原因" },
                            tone = "danger",
                        ),
                    )
                }
            }
        }
        persistTasks()
    }

    suspend fun reviewTask(taskId: String, accept: Boolean, note: String = "") {
        val now = nowIso()
        _tasks.update { list ->
            list.map { task ->
                if (task.id != taskId || task.status != TaskStatus.WAITING_REVIEW) {
                    task
                } else if (accept) {
                    task.copy(
                        status = TaskStatus.DELIVERED,
                        reviewer = "林深",
                        updatedAt = now,
                        plan = task.plan.map { it.copy(status = "done") },
                        timeline = task.timeline + newTimeline(
                            actor = "林深",
                            action = "审核通过并交付",
                            detail = "差异与测试证据已确认；默认未提交、未推送",
                            tone = "success",
                        ),
                    )
                } else {
                    val execution = task.execution ?: newExecution(task)
                    task.copy(
                        status = TaskStatus.RUNNING,
                        updatedAt = now,
                        execution = execution.copy(
                            progress = minOf(35, execution.progress),
                            finishedAt = null,
                            logs = (execution.logs + ExecutionLog(
                                now,
                                "warn",
                                "↺ 用户审核驳回，保留工作区并重新执行验证：${note.ifBlank { "请补充边界测试" }}",
                            )).takeLast(120),
                        ),
                        timeline = task.timeline + newTimeline(
                            actor = "林深",
                            action = "驳回执行结果",
                            detail = note.ifBlank { "要求补充边界用例后重新运行测试" },
                            tone = "warn",
                        ),
                    )
                }
            }
        }
        persistTasks()
    }

    suspend fun cancelTask(taskId: String) {
        val now = nowIso()
        _tasks.update { list ->
            list.map { task ->
                if (task.id != taskId || task.status !in ACTIVE_STATUSES) {
                    task
                } else {
                    task.copy(
                        status = TaskStatus.CANCELLED,
                        updatedAt = now,
                        execution = task.execution?.copy(
                            logs = (task.execution.logs + ExecutionLog(
                                now,
                                "warn",
                                "✋ 用户取消任务，已请求 Worker 终止执行并清理临时产物",
                            )).takeLast(120),
                        ),
                        timeline = task.timeline + newTimeline(
                            actor = "林深",
                            action = "取消任务",
                            detail = "Worker 将停止当前步骤，工作区保留待清理",
                            tone = "danger",
                        ),
                    )
                }
            }
        }
        persistTasks()
    }

    suspend fun retryTask(taskId: String) {
        val now = nowIso()
        _tasks.update { list ->
            list.map { task ->
                if (task.id != taskId || task.status != TaskStatus.FAILED) {
                    task
                } else {
                    val execution = task.execution ?: newExecution(task)
                    task.copy(
                        status = TaskStatus.RUNNING,
                        updatedAt = now,
                        execution = execution.copy(
                            progress = 12,
                            finishedAt = null,
                            logs = (execution.logs + ExecutionLog(
                                now,
                                "info",
                                "↻ 用户选择重试：复用隔离工作区，重新运行失败测试",
                            )).takeLast(120),
                        ),
                        plan = task.plan.map { if (it.status == "failed") it.copy(status = "running") else it },
                        timeline = task.timeline + newTimeline(
                            actor = "林深",
                            action = "手动重试",
                            detail = "复用原工作区重新执行验证",
                            tone = "warn",
                        ),
                    )
                }
            }
        }
        persistTasks()
    }

    // ---------------------------------------------------------------
    // 手动任务
    // ---------------------------------------------------------------

    suspend fun addTask(
        title: String,
        description: String = "",
        project: Project? = null,
        priority: Priority = Priority.P2,
        dueAt: String? = null,
    ): String {
        val now = nowIso()
        val taskId = nextTaskId()
        val summary = description.trim().ifBlank { "手动创建的任务，等待补充描述与上下文。" }
        val projectName = project?.name.orEmpty()
        val task = Task(
            id = taskId,
            title = title.ifBlank { "未命名任务" },
            summary = summary,
            project = projectName,
            repo = project?.repoList?.firstOrNull().orEmpty(),
            status = TaskStatus.RECEIVED,
            priority = priority,
            risk = RiskLevel.LOW,
            source = SourceType.USER,
            sourceLabel = "用户手动创建",
            sourceDetail = "来自手机端新任务入口",
            createdAt = now,
            updatedAt = now,
            dueAt = dueAt,
            targetDevice = "Windows Worker",
            permissions = defaultPermissions(),
            timeline = listOf(
                newTimeline(
                    "林深",
                    "创建任务",
                    if (projectName.isNotBlank()) "手动创建，归属项目：$projectName" else "手动创建，等待补充描述与上下文",
                    "info",
                ),
            ),
        )
        _tasks.update { listOf(task) + it }
        persistTasks()
        return taskId
    }

    // ---------------------------------------------------------------
    // 事件与任务
    // ---------------------------------------------------------------

    suspend fun convertEvent(eventId: String): String? {
        val event = _events.value.find { it.id == eventId && it.status == EventStatus.PENDING } ?: return null
        val now = nowIso()
        val taskId = nextTaskId()
        val newTask = Task(
            id = taskId,
            title = event.title,
            summary = event.summary,
            project = event.project ?: "Aurora 支付平台",
            repo = "lin/aurora-pay",
            status = TaskStatus.UNDERSTANDING,
            priority = Priority.P2,
            risk = RiskLevel.LOW,
            source = event.source,
            sourceLabel = "${event.app} · ${event.id}",
            sourceDetail = event.summary,
            createdAt = now,
            updatedAt = now,
            targetDevice = "Windows Worker",
            plan = emptyList(),
            impacts = emptyList(),
            permissions = defaultPermissions(),
            timeline = listOf(
                newTimeline("林深", "从事件创建任务", "来源 ${event.id} · ${event.app}", "info"),
                newTimeline("Context Engine", "开始理解事件", "正在检索项目上下文与相关记忆", "default"),
            ),
            memories = emptyList(),
            execution = null,
        ).let { created -> created.copy(execution = newExecution(created)) }
        _tasks.update { listOf(newTask) + it }
        _events.update { list ->
            list.map {
                if (it.id == eventId) {
                    it.copy(status = EventStatus.PROCESSED, relatedTaskId = taskId)
                } else {
                    it
                }
            }
        }
        persistTasks()
        persistEvents()
        return taskId
    }

    suspend fun mergeEvent(eventId: String) {
        _events.update { list ->
            list.map { if (it.id == eventId) it.copy(status = EventStatus.MERGED) else it }
        }
        persistEvents()
    }

    suspend fun ignoreEvent(eventId: String) {
        _events.update { list ->
            list.map { if (it.id == eventId) it.copy(status = EventStatus.IGNORED) else it }
        }
        persistEvents()
    }

    /**
     * NotificationListenerService 调用入口。
     * 传入的 title / text 已在端侧脱敏，不包含验证码、卡号或 Token。
     */
    suspend fun ingestNotification(appName: String, title: String, text: String) {
        val now = nowIso()
        val event = EventItem(
            id = "EVT-N${System.currentTimeMillis().toString().takeLast(6)}",
            source = SourceType.ANDROID,
            app = appName,
            title = title.take(80),
            summary = text.take(160),
            receivedAt = now,
            project = "Aurora 支付平台",
            status = EventStatus.PENDING,
            dedupe = DedupeResult.UNIQUE,
            tags = listOf("通知采集", appName),
            raw = text.take(300),
        )
        _events.update { listOf(event) + it }
        persistEvents()
    }

    // ---------------------------------------------------------------
    // 前后端同步入口（仅已实现的接口）
    // ---------------------------------------------------------------

    suspend fun refreshFromServer() {
        if (_session.value !is SessionState.LoggedIn) return
        loadMemories()
        loadChat()
    }

    // ---------------------------------------------------------------
    // 模拟 Worker 实时执行
    // ---------------------------------------------------------------

    private suspend fun tickExecutions() {
        val now = nowIso()
        var changed = false
        _tasks.update { list ->
            list.map { task ->
                when (task.status) {
                    TaskStatus.RUNNING -> {
                        val execution = task.execution ?: return@map task
                        val next = MockData.liveLogs[execution.logs.size % MockData.liveLogs.size]
                        val progress = (execution.progress + (4..6).random()).coerceAtMost(100)
                        val logs = (execution.logs + ExecutionLog(now, next.first, next.second)).takeLast(120)
                        changed = true
                        if (progress >= 100) {
                            task.copy(
                                status = TaskStatus.VERIFYING,
                                updatedAt = now,
                                execution = execution.copy(progress = 100, logs = logs, finishedAt = now),
                                plan = task.plan.map {
                                    if (it.status == "running") it.copy(status = "done") else it
                                },
                                timeline = task.timeline + newTimeline(
                                    "worker-win-01",
                                    "执行完成，进入验证",
                                    "正在收集 diff、日志与产物摘要",
                                    "success",
                                ),
                            )
                        } else {
                            task.copy(
                                updatedAt = now,
                                execution = execution.copy(progress = progress, logs = logs),
                            )
                        }
                    }

                    TaskStatus.VERIFYING -> {
                        val elapsed = runCatching {
                            Duration.between(Instant.parse(task.updatedAt), Instant.now()).toMillis()
                        }.getOrDefault(0L)
                        if (elapsed > 3_200) {
                            changed = true
                            task.copy(
                                status = TaskStatus.WAITING_REVIEW,
                                updatedAt = now,
                                plan = task.plan.map {
                                    if (it.status == "pending") it.copy(status = "done") else it
                                },
                                timeline = task.timeline + newTimeline(
                                    "Result Verifier",
                                    "验证通过，进入待审核",
                                    "证据完整，等待用户确认差异与测试结果",
                                    "warn",
                                ),
                            )
                        } else {
                            task
                        }
                    }

                    else -> task
                }
            }
        }
        if (changed) persistTasks()
    }

    // ---------------------------------------------------------------
    // 持久化（仅任务 / 事件）
    // ---------------------------------------------------------------

    private suspend fun persistTasks() {
        val now = System.currentTimeMillis()
        dao.upsertAll(
            _tasks.value.map {
                CachedItemEntity(KIND_TASK, it.id, json.encodeToString(Task.serializer(), it), now)
            },
        )
    }

    private suspend fun persistEvents() {
        val now = System.currentTimeMillis()
        dao.upsertAll(
            _events.value.map {
                CachedItemEntity(KIND_EVENT, it.id, json.encodeToString(EventItem.serializer(), it), now)
            },
        )
    }

    private suspend fun persistProjects() {
        val now = System.currentTimeMillis()
        val existingIds = dao.getByKind(KIND_PROJECT).map { it.id }.toSet()
        val currentIds = _projects.value.map { it.id }.toSet()
        existingIds.filterNot { it in currentIds }.forEach { dao.delete(KIND_PROJECT, it) }
        dao.upsertAll(
            _projects.value.map {
                CachedItemEntity(KIND_PROJECT, it.id, json.encodeToString(Project.serializer(), it), now)
            },
        )
    }

    private suspend fun persistBindings() {
        val now = System.currentTimeMillis()
        dao.clearKind(KIND_BINDING)
        dao.upsertAll(
            _conversationBindings.value.map {
                CachedItemEntity(
                    KIND_BINDING,
                    it.conversationId,
                    json.encodeToString(ConversationProjectBinding.serializer(), it),
                    now,
                )
            },
        )
    }

    // ---------------------------------------------------------------
    // 映射
    // ---------------------------------------------------------------

    private fun UserDto.toProfile(): UserProfile = UserProfile(
        id = id,
        username = username,
        displayName = display_name.ifBlank { username },
        email = email,
        timezone = timezone,
    )

    private fun MessageDto.toChatMessage(): ChatMessage = ChatMessage(
        id = id.toString(),
        fromUser = role == ROLE_USER,
        text = content,
        failed = status == "failed",
    )

    private fun MemoryEntryDto.toMemoryItem(): MemoryItem {
        val category = MemoryCategory.fromWire(category)
        return MemoryItem(
            id = id.toString(),
            kind = category.toKind(),
            content = text,
            project = "全局",
            source = sourceLabel(source_type),
            createdAt = created_at,
            credibility = confidence.toFloat().coerceIn(0f, 1f),
            status = when (status) {
                "active" -> MemoryStatus.ACTIVE
                "archived" -> MemoryStatus.ARCHIVED
                "superseded" -> MemoryStatus.SUPERSEDED
                else -> MemoryStatus.EXPIRED
            },
            related = keywords,
            category = category,
        )
    }

    private fun sourceLabel(sourceType: String): String = when (sourceType) {
        "user_stated" -> "用户陈述"
        "system_record" -> "系统记录"
        "ai_inferred" -> "AI 推断"
        "history" -> "历史对话"
        "pending_verification" -> "待验证"
        else -> sourceType
    }

    // ---------------------------------------------------------------
    // 工具方法
    // ---------------------------------------------------------------

    private fun newExecution(task: Task): Execution = Execution(
        workerId = "worker-win-01",
        workerName = "Windows Worker · 工作站",
        workspace = "D:\\worktrees\\aurora\\${task.id}",
        branch = "task/${task.id.lowercase()}",
    )

    private fun newTimeline(
        actor: String,
        action: String,
        detail: String? = null,
        tone: String = "default",
    ) = TimelineItem(
        id = "tl-${System.nanoTime()}",
        time = nowIso(),
        actor = actor,
        action = action,
        detail = detail,
        tone = tone,
    )

    private fun defaultPermissions() = listOf(
        PermissionItem("read_repo", "读取授权仓库", "只读访问授权仓库", true, RiskLevel.LOW),
        PermissionItem("write_workspace", "写入隔离工作区", "仅修改本任务工作区", true, RiskLevel.MEDIUM),
        PermissionItem("run_command", "执行白名单命令", "仅允许白名单命令", true, RiskLevel.MEDIUM),
        PermissionItem("run_tests", "运行自动测试", "运行测试并回传日志", true, RiskLevel.LOW),
        PermissionItem("git_commit", "创建本地提交", "默认禁止", false, RiskLevel.HIGH),
        PermissionItem("push_remote", "推送远程分支", "默认禁止", false, RiskLevel.HIGH),
        PermissionItem("deploy", "部署或迁移", "默认禁止", false, RiskLevel.HIGH),
    )

    private fun nextTaskId(): String {
        val max = _tasks.value.mapNotNull { it.id.removePrefix("MF-").toIntOrNull() }.maxOrNull() ?: 2041
        return "MF-${max + 1}"
    }

    private fun nowIso(): String = Instant.now().toString()

    private fun defaultProjects(): List<Project> = listOf(
        MockData.project.copy(
            keywords = listOf("Aurora", "支付", "退款"),
            repos = listOf("lin/aurora-pay"),
            repoLinks = listOf(RepoLink("lin/aurora-pay", "feat/refund-partial")),
            active = true,
        ),
        Project(
            id = "nebula",
            name = "Nebula 文档站",
            repo = "lin/nebula-docs",
            stack = listOf("React", "Vite", "MDX"),
            branch = "main",
            progress = 0,
            lastWorked = nowIso(),
            keywords = listOf("Nebula", "文档", "docs"),
            repos = listOf("lin/nebula-docs"),
            repoLinks = listOf(RepoLink("lin/nebula-docs", "main")),
            active = false,
        ),
    )

    companion object {
        private const val TICK_MILLIS = 3_500L
        private const val KIND_TASK = "task"
        private const val KIND_EVENT = "event"
        private const val KIND_PROJECT = "project"
        private const val KIND_BINDING = "project_binding"
        private const val ROLE_USER = "user"
        private const val ROLE_ASSISTANT = "assistant"

        private val ACTIVE_STATUSES = setOf(
            TaskStatus.READY,
            TaskStatus.RUNNING,
            TaskStatus.VERIFYING,
        )
    }
}
