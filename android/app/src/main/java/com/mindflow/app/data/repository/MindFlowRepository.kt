package com.mindflow.app.data.repository

import com.mindflow.app.data.local.CachedItemDao
import com.mindflow.app.data.local.CachedItemEntity
import com.mindflow.app.data.mock.MockData
import com.mindflow.app.data.model.*
import com.mindflow.app.data.remote.MindFlowApi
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
import java.time.Duration
import java.time.Instant

/**
 * 离线优先的数据仓库：
 * 1. App 启动先恢复 Room 缓存，没有缓存则写入演示数据；
 * 2. 用户审批 / 驳回 / 审核只提交决策，状态仍由服务端定义；
 * 3. Worker 执行进度以本地模拟方式推进，便于离线演示；
 * 4. 通知监听服务产生的脱敏事件写入同一事件流。
 */
class MindFlowRepository(
    private val dao: CachedItemDao,
    private val api: MindFlowApi? = null,
) {

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private val json = Json {
        ignoreUnknownKeys = true
        encodeDefaults = true
        explicitNulls = false
    }

    private val _tasks = MutableStateFlow(MockData.tasks)
    private val _events = MutableStateFlow(MockData.events)
    private val _memories = MutableStateFlow(MockData.memories)
    private val _devices = MutableStateFlow(MockData.devices)

    val tasks: StateFlow<List<Task>> = _tasks.asStateFlow()
    val events: StateFlow<List<EventItem>> = _events.asStateFlow()
    val memories: StateFlow<List<MemoryItem>> = _memories.asStateFlow()
    val devices: StateFlow<List<DeviceInfo>> = _devices.asStateFlow()

    init {
        scope.launch {
            restoreCache()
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

        val cachedMemories = dao.getByKind(KIND_MEMORY).mapNotNull { row ->
            runCatching { json.decodeFromString(MemoryItem.serializer(), row.payload) }.getOrNull()
        }
        if (cachedMemories.isNotEmpty()) {
            _memories.value = cachedMemories
        } else {
            persistMemories()
        }
    }

    // ---------------------------------------------------------------
    // 用户决策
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
        var deliveredTask: Task? = null
        _tasks.update { list ->
            list.map { task ->
                if (task.id != taskId || task.status != TaskStatus.WAITING_REVIEW) {
                    task
                } else if (accept) {
                    val updated = task.copy(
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
                    deliveredTask = updated
                    updated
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
        deliveredTask?.let { task ->
            val memory = MemoryItem(
                id = nextMemoryId(),
                kind = MemoryKind.SUMMARY,
                content = "${task.id} 已交付：${task.title}。执行结果通过人工审核，相关测试与差异已归档。",
                project = task.project,
                source = "${task.id} 任务产物",
                createdAt = now,
                credibility = 0.9f,
                related = listOf(task.id),
            )
            _memories.update { listOf(memory) + it }
            persistMemories()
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

    suspend fun addTask(title: String): String {
        val now = nowIso()
        val taskId = nextTaskId()
        val task = Task(
            id = taskId,
            title = title.ifBlank { "未命名任务" },
            summary = "手动创建的任务，等待补充描述与上下文。",
            project = "Aurora 支付平台",
            repo = "lin/aurora-pay",
            status = TaskStatus.RECEIVED,
            priority = Priority.P2,
            risk = RiskLevel.LOW,
            source = SourceType.USER,
            sourceLabel = "用户手动创建",
            sourceDetail = "来自手机端新任务入口",
            createdAt = now,
            updatedAt = now,
            targetDevice = "Windows Worker",
            permissions = defaultPermissions(),
            timeline = listOf(
                newTimeline("林深", "创建任务", "手动创建，等待补充描述与上下文", "info"),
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
    // 记忆
    // ---------------------------------------------------------------

    suspend fun addMemory(
        content: String,
        kind: MemoryKind = MemoryKind.FACT,
        source: String = "用户手动添加",
        project: String = "全局",
    ) {
        val memory = MemoryItem(
            id = nextMemoryId(),
            kind = kind,
            content = content,
            project = project,
            source = source,
            createdAt = nowIso(),
            credibility = 1f,
        )
        _memories.update { listOf(memory) + it }
        persistMemories()
    }

    suspend fun deleteMemory(memoryId: String) {
        _memories.update { list -> list.filterNot { it.id == memoryId } }
        persistMemories()
    }

    // ---------------------------------------------------------------
    // 可选：与后端同步
    // ---------------------------------------------------------------

    suspend fun refreshFromServer() {
        val remoteApi = api ?: return
        runCatching { remoteApi.getTasks() }
            .onSuccess { remote ->
                if (remote.isNotEmpty()) {
                    _tasks.value = remote
                    persistTasks()
                }
            }
        runCatching { remoteApi.getEvents() }
            .onSuccess { remote ->
                if (remote.isNotEmpty()) {
                    _events.value = remote
                    persistEvents()
                }
            }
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
    // 持久化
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

    private suspend fun persistMemories() {
        val now = System.currentTimeMillis()
        dao.upsertAll(
            _memories.value.map {
                CachedItemEntity(KIND_MEMORY, it.id, json.encodeToString(MemoryItem.serializer(), it), now)
            },
        )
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

    private fun nextMemoryId(): String {
        val max = _memories.value.mapNotNull { it.id.removePrefix("M-").toIntOrNull() }.maxOrNull() ?: 1
        return "M-${max + 1}"
    }

    private fun nowIso(): String = Instant.now().toString()

    companion object {
        private const val TICK_MILLIS = 3_500L
        private const val KIND_TASK = "task"
        private const val KIND_EVENT = "event"
        private const val KIND_MEMORY = "memory"

        private val ACTIVE_STATUSES = setOf(
            TaskStatus.READY,
            TaskStatus.RUNNING,
            TaskStatus.VERIFYING,
        )
    }
}
