package com.mindflow.app.data.model

import kotlinx.serialization.Serializable

@Serializable
enum class TaskStatus(val label: String) {
    RECEIVED("已接收"),
    UNDERSTANDING("理解中"),
    WAITING_CONFIRMATION("待确认"),
    READY("已授权"),
    RUNNING("执行中"),
    VERIFYING("验证中"),
    WAITING_REVIEW("待你审核"),
    DELIVERED("已交付"),
    FAILED("执行失败"),
    CANCELLED("已取消"),
    ARCHIVED("已归档"),
}

@Serializable
enum class SourceType(val label: String) {
    ANDROID("Android 通知"),
    DINGTALK("钉钉"),
    FEISHU("飞书"),
    GITHUB("GitHub"),
    USER("用户输入"),
    SYSTEM("系统生成"),
}

@Serializable
enum class Priority(val label: String) {
    P0("P0 紧急"),
    P1("P1 高"),
    P2("P2 普通"),
}

@Serializable
enum class RiskLevel(val label: String) {
    LOW("低风险"),
    MEDIUM("中风险"),
    HIGH("高风险"),
}

@Serializable
enum class ImpactType(val label: String) {
    TASK("历史任务"),
    MODULE("代码模块"),
    API("接口"),
    TEST("测试"),
    DECISION("技术决策"),
    FILE("文件"),
}

@Serializable
enum class ImpactRelation(val label: String) {
    CONFIRMED("已确认"),
    SUSPECTED("推测"),
    PENDING("待确认"),
}

@Serializable
enum class EventStatus(val label: String) {
    PENDING("待处理"),
    PROCESSED("已处理"),
    MERGED("已合并"),
    IGNORED("已忽略"),
}

@Serializable
enum class DedupeResult(val label: String) {
    UNIQUE("唯一条目"),
    DUPLICATE("重复事件"),
    SUPPLEMENT("补充信息"),
}

@Serializable
enum class MemoryKind(val label: String) {
    DECISION("技术决策"),
    FACT("事实"),
    PREFERENCE("偏好"),
    ISSUE("问题记录"),
    SUMMARY("任务摘要"),
}

@Serializable
enum class MemoryStatus(val label: String) {
    ACTIVE("有效"),
    CONFLICT("冲突待确认"),
    ARCHIVED("已归档"),
    SUPERSEDED("已替换"),
    EXPIRED("已过期"),
}

/**
 * 后端记忆分类（docs/api/API_CONVENTIONS.md §4.2）。
 * 与本地演示用的 [MemoryKind] 并存：MemoryKind 仍用于任务卡片着色。
 */
@Serializable
enum class MemoryCategory(val wire: String, val label: String) {
    IDENTITY("identity", "身份"),
    STUDY("study", "学习"),
    GOALS("goals", "目标"),
    PREFERENCE("preference", "偏好"),
    PEOPLE("people", "人物"),
    CONSTRAINT("constraint", "约束"),
    STACK("stack", "技术栈"),
    PROJECT("project", "项目"),
    ;

    fun toKind(): MemoryKind = when (this) {
        PREFERENCE -> MemoryKind.PREFERENCE
        CONSTRAINT -> MemoryKind.DECISION
        else -> MemoryKind.FACT
    }

    companion object {
        fun fromWire(value: String?): MemoryCategory =
            entries.firstOrNull { it.wire.equals(value, ignoreCase = true) } ?: PROJECT
    }
}

@Serializable
enum class DeviceKind(val label: String) {
    ANDROID("移动端"),
    CLOUD("云端中枢"),
    WORKER("执行节点"),
}

@Serializable
enum class DeviceStatus(val label: String) {
    ONLINE("在线"),
    BUSY("执行中"),
    OFFLINE("离线"),
}

@Serializable
data class RepoLink(
    val repo: String,
    val branch: String = "",
)

@Serializable
data class Project(
    val id: String,
    val name: String,
    val repo: String,
    val stack: List<String>,
    val branch: String,
    val progress: Int,
    val lastWorked: String,
    val keywords: List<String> = emptyList(),
    val repos: List<String> = emptyList(),
    val repoLinks: List<RepoLink> = emptyList(),
    val active: Boolean = true,
) {
    val repoList: List<String>
        get() = repos.ifEmpty { listOfNotNull(repo.takeIf { it.isNotBlank() }) }

    /** 兼容旧数据：没有 repoLinks 时用 repo/repos/branch 还原。 */
    val links: List<RepoLink>
        get() = repoLinks.ifEmpty {
            repoList.mapIndexed { index, repoName ->
                RepoLink(repoName, if (index == 0) branch else "")
            }
        }
}

@Serializable
data class ConversationProjectBinding(
    val conversationId: String,
    val projectIds: List<String> = emptyList(),
    val primaryProjectId: String? = null,
)

@Serializable
data class PlanStep(
    val id: String,
    val title: String,
    val detail: String,
    val status: String = "pending",
)

@Serializable
data class ImpactItem(
    val id: String,
    val type: ImpactType,
    val name: String,
    val path: String? = null,
    val confidence: Float,
    val evidence: String,
    val relation: ImpactRelation,
)

@Serializable
data class PermissionItem(
    val key: String,
    val label: String,
    val detail: String,
    val granted: Boolean,
    val risk: RiskLevel,
)

@Serializable
data class TimelineItem(
    val id: String,
    val time: String,
    val actor: String,
    val action: String,
    val detail: String? = null,
    val tone: String = "default",
)

@Serializable
data class MemoryRef(
    val id: String,
    val content: String,
    val source: String,
    val credibility: Float,
)

@Serializable
data class ExecutionLog(
    val time: String,
    val level: String,
    val text: String,
)

@Serializable
data class TestResult(
    val name: String,
    val suite: String,
    val status: String,
    val duration: Double,
    val note: String? = null,
)

@Serializable
data class Artifact(
    val name: String,
    val kind: String,
    val size: String,
)

@Serializable
data class ExecutionStats(
    val files: Int,
    val additions: Int,
    val deletions: Int,
    val tests: Int,
    val passed: Int,
)

@Serializable
data class Execution(
    val workerId: String,
    val workerName: String,
    val workspace: String,
    val branch: String,
    val startedAt: String? = null,
    val finishedAt: String? = null,
    val progress: Int = 0,
    val logs: List<ExecutionLog> = emptyList(),
    val tests: List<TestResult> = emptyList(),
    val artifacts: List<Artifact> = emptyList(),
    val stats: ExecutionStats? = null,
    val diff: String = "",
)

@Serializable
data class RequirementChange(
    val before: String,
    val after: String,
    val summary: String,
)

@Serializable
data class Task(
    val id: String,
    val title: String,
    val summary: String,
    val project: String,
    val repo: String,
    val status: TaskStatus,
    val priority: Priority,
    val risk: RiskLevel,
    val source: SourceType,
    val sourceLabel: String,
    val sourceDetail: String,
    val createdAt: String,
    val updatedAt: String,
    val dueAt: String? = null,
    val targetDevice: String,
    val plan: List<PlanStep> = emptyList(),
    val impacts: List<ImpactItem> = emptyList(),
    val permissions: List<PermissionItem> = emptyList(),
    val timeline: List<TimelineItem> = emptyList(),
    val memories: List<MemoryRef> = emptyList(),
    val execution: Execution? = null,
    val requirementChange: RequirementChange? = null,
    val approvalNote: String? = null,
    val reviewer: String? = null,
)

@Serializable
data class EventItem(
    val id: String,
    val source: SourceType,
    val app: String,
    val title: String,
    val summary: String,
    val receivedAt: String,
    val project: String? = null,
    val status: EventStatus = EventStatus.PENDING,
    val relatedTaskId: String? = null,
    val dedupe: DedupeResult = DedupeResult.UNIQUE,
    val matchedWith: String? = null,
    val tags: List<String> = emptyList(),
    val raw: String? = null,
)

@Serializable
data class MemoryItem(
    val id: String,
    val kind: MemoryKind,
    val content: String,
    val project: String,
    val source: String,
    val createdAt: String,
    val credibility: Float,
    val status: MemoryStatus = MemoryStatus.ACTIVE,
    val related: List<String> = emptyList(),
    val category: MemoryCategory? = null,
)

// ---------------------------------------------------------------
// 会话与对话（服务端状态，不做本地序列化缓存）
// ---------------------------------------------------------------

data class UserProfile(
    val id: Long,
    val username: String,
    val displayName: String,
    val email: String?,
    val timezone: String,
) {
    val displayInitial: String
        get() = displayName.ifBlank { username }.take(1).uppercase()
}

sealed interface SessionState {
    data object Checking : SessionState
    data object LoggedOut : SessionState
    data class LoggedIn(val user: UserProfile) : SessionState
}

data class ChatMessage(
    val id: String,
    val fromUser: Boolean,
    val text: String,
    val failed: Boolean = false,
)

@Serializable
data class DeviceInfo(
    val id: String,
    val name: String,
    val kind: DeviceKind,
    val status: DeviceStatus,
    val version: String,
    val detail: String,
    val metrics: List<DeviceMetric>,
    val lastSeen: String,
)

@Serializable
data class DeviceMetric(
    val label: String,
    val value: String,
    val percent: Int,
)
