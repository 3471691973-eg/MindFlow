package com.mindflow.app.ui.screens

import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.mindflow.app.data.remote.dto.AgentApprovalDto
import com.mindflow.app.data.remote.dto.AgentBudgetDto
import com.mindflow.app.data.remote.dto.AgentContextRefDto
import com.mindflow.app.data.remote.dto.AgentEventDto
import com.mindflow.app.data.remote.dto.AgentPlanDto
import com.mindflow.app.data.remote.dto.AgentPolicyDto
import com.mindflow.app.data.remote.dto.AgentPolicyUpdateRequest
import com.mindflow.app.data.remote.dto.AgentRunDetailDto
import com.mindflow.app.data.remote.dto.AgentRunDto
import com.mindflow.app.data.remote.dto.AgentStepDto
import com.mindflow.app.data.remote.dto.AgentToolDefinitionDto
import com.mindflow.app.data.remote.dto.AgentToolGrantDto
import com.mindflow.app.data.repository.AgentUiState
import com.mindflow.app.ui.MindFlowViewModel
import com.mindflow.app.ui.components.Chip
import com.mindflow.app.ui.components.EmptyHint
import com.mindflow.app.ui.components.MindFlowCard
import com.mindflow.app.ui.components.glassTextFieldColors
import com.mindflow.app.ui.theme.MindFlowAmber
import com.mindflow.app.ui.theme.MindFlowGreen
import com.mindflow.app.ui.theme.MindFlowMint
import com.mindflow.app.ui.theme.MindFlowRed
import com.mindflow.app.ui.theme.MindFlowText
import com.mindflow.app.ui.theme.MindFlowTextSecondary
import com.mindflow.app.ui.theme.MindFlowTextTertiary
import kotlinx.serialization.json.JsonObject

data class AgentActions(
    val refresh: () -> Unit = {},
    val createRun: (String, String, AgentBudgetDto, List<AgentContextRefDto>) -> Unit = { _, _, _, _ -> },
    val selectRun: (Long) -> Unit = {},
    val selectPlanVersion: (Long, Int) -> Unit = { _, _ -> },
    val refreshSelectedRun: () -> Unit = {},
    val cancelRun: (Long, String) -> Unit = { _, _ -> },
    val pauseRun: (Long) -> Unit = {},
    val resumeRun: (Long) -> Unit = {},
    val replanRun: (Long) -> Unit = {},
    val approve: (Long, String) -> Unit = { _, _ -> },
    val reject: (Long, String) -> Unit = { _, _ -> },
    val createGrant: (String, List<Long>, List<String>, String, String) -> Unit = { _, _, _, _, _ -> },
    val updateGrant: (Long, Boolean?, List<Long>?, List<String>?, String?, String?) -> Unit =
        { _, _, _, _, _, _ -> },
    val revokeGrant: (Long, String) -> Unit = { _, _ -> },
    val savePolicy: (AgentPolicyUpdateRequest) -> Unit = {},
    val setKillSwitch: (Boolean, String) -> Unit = { _, _ -> },
    val clearMessage: () -> Unit = {},
)

private val agentTabs = listOf("首页", "新目标", "计划", "运行", "审批", "工具", "设置")

private fun statusLabel(status: String): String = when (status) {
    "queued" -> "排队中"
    "planning" -> "规划中"
    "ready" -> "计划已就绪（仅规划）"
    "running" -> "运行中"
    "paused" -> "已暂停"
    "waiting_approval" -> "等待审批"
    "retrying" -> "重试中"
    "completed" -> "已完成"
    "failed" -> "失败"
    "cancelled" -> "已取消"
    "expired" -> "已过期"
    "pending" -> "待执行"
    "succeeded" -> "成功"
    "skipped" -> "已跳过"
    "approved" -> "已批准"
    "rejected" -> "已拒绝"
    else -> status
}

private fun statusColor(status: String) = when (status) {
    "completed", "succeeded", "approved" -> MindFlowGreen
    "failed", "rejected", "cancelled", "expired" -> MindFlowRed
    "waiting_approval", "paused", "retrying" -> MindFlowAmber
    else -> MindFlowMint
}

private fun parseIds(text: String): List<Long> =
    text.split(',', '，', ' ', '\n').mapNotNull { it.trim().toLongOrNull() }.filter { it > 0 }

private fun parseNames(text: String): List<String> =
    text.split(',', '，', ' ', '\n').map { it.trim() }.filter { it.isNotEmpty() }.distinct()

private fun previewText(obj: JsonObject?): String =
    obj?.toString()?.take(240) ?: "（无参数摘要）"

@Composable
fun AgentCenterScreen(viewModel: MindFlowViewModel) {
    val state by viewModel.agent.collectAsStateWithLifecycle()
    LaunchedEffect(Unit) { viewModel.refreshAgent() }
    AgentCenterContent(
        state = state,
        actions = AgentActions(
            refresh = { viewModel.refreshAgent() },
            createRun = { goal, mode, budget, refs ->
                viewModel.createAgentRun(goal, mode, budget, refs)
            },
            selectRun = { viewModel.selectAgentRun(it) },
            selectPlanVersion = { runId, version -> viewModel.selectAgentPlanVersion(runId, version) },
            refreshSelectedRun = { viewModel.refreshSelectedAgentRun() },
            cancelRun = { id, reason -> viewModel.cancelAgentRun(id, reason) },
            pauseRun = { viewModel.pauseAgentRun(it) },
            resumeRun = { viewModel.resumeAgentRun(it) },
            replanRun = { viewModel.replanAgentRun(it) },
            approve = { id, note -> viewModel.approveAgent(id, note) },
            reject = { id, reason -> viewModel.rejectAgent(id, reason) },
            createGrant = { tool, projects, workspaces, risk, approval ->
                viewModel.createAgentGrant(tool, projects, workspaces, risk, approval)
            },
            updateGrant = { id, enabled, projects, workspaces, risk, approval ->
                viewModel.updateAgentGrant(id, enabled, projects, workspaces, risk, approval)
            },
            revokeGrant = { id, reason -> viewModel.revokeAgentGrant(id, reason) },
            savePolicy = { viewModel.saveAgentPolicy(it) },
            setKillSwitch = { enabled, reason -> viewModel.setAgentKillSwitch(enabled, reason) },
            clearMessage = { viewModel.clearAgentMessage() },
        ),
    )
}

@Composable
fun AgentCenterContent(
    state: AgentUiState,
    actions: AgentActions = AgentActions(),
    initialTab: String = "首页",
    initialGoal: String = "",
    initialAutonomyMode: String = "supervised",
    initialGrantProjectIds: String = "",
    initialGrantWorkspaces: String = "",
    initialRejectReason: String = "",
    initialCancelReason: String = "",
) {
    var tab by rememberSaveable { mutableStateOf(if (initialTab in agentTabs) initialTab else "首页") }
    val busy = state.actionInFlight != null
    val policy = state.policy ?: state.overview?.policy

    Column(
        modifier = Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(PaddingValues(16.dp)),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .horizontalScroll(rememberScrollState()),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            agentTabs.forEach { label ->
                FilterChip(
                    selected = tab == label,
                    onClick = { tab = label },
                    label = { Text(label) },
                )
            }
        }

        if (state.error != null) {
            MindFlowCard {
                Text("错误：${state.error}", color = MindFlowRed, fontWeight = FontWeight.Medium)
                Spacer(Modifier.height(8.dp))
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Button(onClick = actions.refresh, enabled = state.error != null) {
                        Text("重试")
                    }
                    OutlinedButton(onClick = actions.clearMessage) { Text("关闭") }
                }
            }
        }
        if (state.message != null) {
            Text(state.message, color = MindFlowGreen, style = MaterialTheme.typography.bodySmall)
        }
        if (state.loading) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                CircularProgressIndicator(Modifier.width(18.dp).height(18.dp))
                Spacer(Modifier.width(8.dp))
                Text("正在加载 Agent 数据…", color = MindFlowTextSecondary)
            }
        }

        when (tab) {
            "首页" -> AgentHomeTab(state, actions, policy) { tab = it }
            "新目标" -> AgentGoalTab(state, actions, busy, initialGoal, initialAutonomyMode)
            "计划" -> AgentPlanTab(state, actions)
            "运行" -> AgentRunTab(state, actions, busy, initialCancelReason)
            "审批" -> AgentApprovalTab(state, actions, busy, initialRejectReason)
            "工具" -> AgentToolsTab(
                state, actions, busy, initialGrantProjectIds, initialGrantWorkspaces
            )
            "设置" -> AgentSettingsTab(state, actions, busy, policy)
        }
        Spacer(Modifier.height(24.dp))
    }
}

@Composable
private fun AgentHomeTab(
    state: AgentUiState,
    actions: AgentActions,
    policy: AgentPolicyDto?,
    onTab: (String) -> Unit,
) {
    MindFlowCard {
        Text("Agent Center", style = MaterialTheme.typography.titleMedium, color = MindFlowText, fontWeight = FontWeight.SemiBold)
        Text(
            "自主模式：${policy?.autonomy_mode ?: "supervised"} · Agent：${if (policy?.enabled == false) "已停用" else "已启用"}",
            color = MindFlowTextSecondary,
            style = MaterialTheme.typography.bodySmall,
        )
        Text(
            if (policy?.kill_switch == true) "Kill Switch：已开启（所有新执行被阻断）" else "Kill Switch：未开启",
            color = if (policy?.kill_switch == true) MindFlowRed else MindFlowTextSecondary,
            style = MaterialTheme.typography.bodySmall,
        )
        Spacer(Modifier.height(8.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Chip("进行中 ${state.overview?.active_runs ?: 0}", MindFlowMint)
            Chip("等待审批 ${state.overview?.waiting_approvals ?: 0}", MindFlowAmber)
            Chip("已完成 ${state.overview?.completed_runs ?: 0}", MindFlowGreen)
        }
        Spacer(Modifier.height(10.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Button(onClick = actions.refresh, enabled = !state.loading && !state.refreshing) {
                Text(if (state.refreshing) "刷新中…" else "刷新")
            }
            OutlinedButton(onClick = { onTab("新目标") }) { Text("创建目标") }
            OutlinedButton(onClick = { onTab("审批") }) { Text("审批中心") }
        }
    }

    MindFlowCard {
        Text("最近运行", color = MindFlowText, fontWeight = FontWeight.SemiBold)
        val runs = state.overview?.recent_runs ?: state.runs.take(5)
        if (runs.isEmpty()) {
            EmptyHint("暂无 Agent 运行记录")
        } else {
            runs.forEach { run ->
                AgentRunRow(run) {
                    actions.selectRun(run.id)
                    onTab("运行")
                }
            }
        }
    }

    MindFlowCard {
        Text("最近失败与阻塞", color = MindFlowText, fontWeight = FontWeight.SemiBold)
        val failed = state.runs.filter { it.status == "failed" || it.status == "expired" }.take(3)
        if (failed.isEmpty()) {
            EmptyHint("暂无失败运行")
        } else {
            failed.forEach { run ->
                Text(
                    "#${run.id} ${run.goal.take(30)} · ${statusLabel(run.status)}",
                    color = MindFlowRed,
                    style = MaterialTheme.typography.bodySmall,
                )
            }
        }
        if ((state.overview?.waiting_approvals ?: 0) > 0) {
            Spacer(Modifier.height(6.dp))
            Text(
                "有 ${state.overview?.waiting_approvals} 个操作等待审批",
                color = MindFlowAmber,
                style = MaterialTheme.typography.bodySmall,
            )
        }
    }
}

@Composable
private fun AgentRunRow(run: AgentRunDto, onClick: () -> Unit) {
    Row(
        modifier = Modifier.fillMaxWidth().padding(vertical = 4.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Column(Modifier.weight(1f)) {
            Text("#${run.id} ${run.goal.take(40)}", color = MindFlowText)
            Text(
                "模式 ${run.autonomy_mode} · 计划 v${run.plan_version} · ${run.created_at}",
                color = MindFlowTextTertiary,
                style = MaterialTheme.typography.labelSmall,
            )
        }
        Chip(statusLabel(run.status), statusColor(run.status))
        Spacer(Modifier.width(6.dp))
        OutlinedButton(onClick = onClick) { Text("查看") }
    }
}

@Composable
private fun AgentGoalTab(
    state: AgentUiState,
    actions: AgentActions,
    busy: Boolean,
    initialGoal: String,
    initialAutonomyMode: String,
) {
    var goal by rememberSaveable { mutableStateOf(initialGoal) }
    var autonomy by rememberSaveable { mutableStateOf(initialAutonomyMode) }
    var projectId by rememberSaveable { mutableStateOf("") }
    var maxToolCalls by rememberSaveable { mutableStateOf("15") }
    var maxModelCalls by rememberSaveable { mutableStateOf("8") }
    var maxTokens by rememberSaveable { mutableStateOf("20000") }
    var maxSeconds by rememberSaveable { mutableStateOf("600") }
    var localError by rememberSaveable { mutableStateOf<String?>(null) }

    MindFlowCard {
        Text("创建 Agent 目标", style = MaterialTheme.typography.titleMedium, color = MindFlowText)
        Text(
            "目标只会由服务端按已授权工具和策略执行；Assist 仅规划不执行。",
            color = MindFlowTextSecondary,
            style = MaterialTheme.typography.bodySmall,
        )
        Spacer(Modifier.height(8.dp))
        OutlinedTextField(
            value = goal,
            onValueChange = { goal = it; localError = null },
            label = { Text("目标") },
            modifier = Modifier.fillMaxWidth(),
            colors = glassTextFieldColors(),
        )
        Spacer(Modifier.height(8.dp))
        Text("自主模式", color = MindFlowTextSecondary, style = MaterialTheme.typography.labelMedium)
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            listOf("assist" to "Assist", "supervised" to "Supervised", "autonomous" to "Autonomous")
                .forEach { (value, label) ->
                    FilterChip(
                        selected = autonomy == value,
                        onClick = { autonomy = value },
                        label = { Text(label) },
                    )
                }
        }
        Spacer(Modifier.height(8.dp))
        OutlinedTextField(
            value = projectId,
            onValueChange = { projectId = it },
            label = { Text("关联项目 ID（可选）") },
            modifier = Modifier.fillMaxWidth(),
            colors = glassTextFieldColors(),
        )
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            OutlinedTextField(
                value = maxToolCalls,
                onValueChange = { maxToolCalls = it },
                label = { Text("最大工具调用") },
                modifier = Modifier.weight(1f),
                colors = glassTextFieldColors(),
            )
            OutlinedTextField(
                value = maxModelCalls,
                onValueChange = { maxModelCalls = it },
                label = { Text("最大模型调用") },
                modifier = Modifier.weight(1f),
                colors = glassTextFieldColors(),
            )
        }
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            OutlinedTextField(
                value = maxTokens,
                onValueChange = { maxTokens = it },
                label = { Text("最大 Token") },
                modifier = Modifier.weight(1f),
                colors = glassTextFieldColors(),
            )
            OutlinedTextField(
                value = maxSeconds,
                onValueChange = { maxSeconds = it },
                label = { Text("最大执行秒数") },
                modifier = Modifier.weight(1f),
                colors = glassTextFieldColors(),
            )
        }
        Spacer(Modifier.height(8.dp))
        if (localError != null) Text(localError!!, color = MindFlowRed)
        Button(
            enabled = !busy && !state.loading,
            onClick = {
                if (goal.isBlank()) {
                    localError = "请输入目标"
                } else {
                    val refs = projectId.trim().toLongOrNull()?.takeIf { it > 0 }?.let {
                        listOf(AgentContextRefDto(type = "project", id = it))
                    } ?: emptyList()
                    actions.createRun(
                        goal.trim(),
                        autonomy,
                        AgentBudgetDto(
                            max_tool_calls = maxToolCalls.trim().toIntOrNull(),
                            max_model_calls = maxModelCalls.trim().toIntOrNull(),
                            max_tokens = maxTokens.trim().toIntOrNull(),
                            max_execution_seconds = maxSeconds.trim().toIntOrNull(),
                        ),
                        refs,
                    )
                }
            },
        ) {
            Text(if (state.actionInFlight == "create_run") "创建中…" else "创建并开始")
        }
    }
}

@Composable
private fun AgentPlanTab(state: AgentUiState, actions: AgentActions) {
    val planResponse = state.selectedPlan
    val plan: AgentPlanDto? = planResponse?.active
    MindFlowCard {
        Text("Plan Viewer", style = MaterialTheme.typography.titleMedium, color = MindFlowText)
        if (state.selectedRun == null) {
            EmptyHint("请先在首页或运行页选择一个 Agent 运行")
            return@MindFlowCard
        }
        Text(
            "运行 #${state.selectedRun.id} · ${state.selectedRun.goal.take(60)}",
            color = MindFlowTextSecondary,
            style = MaterialTheme.typography.bodySmall,
        )
        if (planResponse != null && planResponse.versions.isNotEmpty()) {
            Spacer(Modifier.height(6.dp))
            Row(
                modifier = Modifier.horizontalScroll(rememberScrollState()),
                horizontalArrangement = Arrangement.spacedBy(6.dp),
            ) {
                planResponse.versions.forEach { version ->
                    FilterChip(
                        selected = plan?.version == version.version,
                        onClick = { actions.selectPlanVersion(state.selectedRun.id, version.version) },
                        label = { Text(if (version.is_active) "v${version.version} 当前" else "v${version.version}") },
                    )
                }
            }
        }
        if (plan == null) {
            EmptyHint("暂无执行计划")
        } else {
            Spacer(Modifier.height(8.dp))
            Text("目标摘要：${plan.goal_summary}", color = MindFlowText)
            Text("预期结果：${plan.expected_outcome}", color = MindFlowTextSecondary)
            if (plan.assumptions.isNotEmpty()) {
                Text("假设：${plan.assumptions.joinToString("；")}", color = MindFlowTextTertiary)
            }
            Text(
                "计划版本 v${plan.version} · ${plan.steps.size} 步 · 创建者 ${plan.created_by}",
                color = MindFlowTextTertiary,
                style = MaterialTheme.typography.labelSmall,
            )
            plan.steps.forEach { step -> AgentStepCard(step) }
        }
    }
}

@Composable
private fun AgentStepCard(step: AgentStepDto) {
    Column(Modifier.fillMaxWidth().padding(vertical = 6.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("#${step.sequence} ${step.title}", color = MindFlowText, fontWeight = FontWeight.Medium, modifier = Modifier.weight(1f))
            Chip(step.risk_level.ifBlank { "L0" }, MindFlowAmber)
            Spacer(Modifier.width(4.dp))
            Chip(statusLabel(step.status), statusColor(step.status))
        }
        Text(
            "工具：${step.tool_name} · 步骤 ${step.step_key} · 重试 ${step.retry_count}/${step.max_retries}",
            color = MindFlowTextSecondary,
            style = MaterialTheme.typography.bodySmall,
        )
        if (step.dependencies.isNotEmpty()) {
            Text("依赖：${step.dependencies.joinToString(", ")}", color = MindFlowTextTertiary, style = MaterialTheme.typography.labelSmall)
        }
        Text("参数：${previewText(step.input_json as? JsonObject)}", color = MindFlowTextTertiary, style = MaterialTheme.typography.labelSmall)
        if (step.error != null) {
            Text("错误：${step.error.toString().take(200)}", color = MindFlowRed, style = MaterialTheme.typography.labelSmall)
        }
    }
}

@Composable
private fun AgentRunTab(
    state: AgentUiState,
    actions: AgentActions,
    busy: Boolean,
    initialCancelReason: String,
) {
    val run: AgentRunDetailDto? = state.selectedRun
    var cancelReason by rememberSaveable { mutableStateOf(initialCancelReason) }
    MindFlowCard {
        Text("Agent Run 详情", style = MaterialTheme.typography.titleMedium, color = MindFlowText)
        if (run == null) {
            EmptyHint("暂无选中的运行")
            return@MindFlowCard
        }
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("运行 #${run.id}", color = MindFlowText, fontWeight = FontWeight.SemiBold, modifier = Modifier.weight(1f))
            Chip(statusLabel(run.status), statusColor(run.status))
        }
        Text("目标：${run.goal}", color = MindFlowText)
        Text(
            "模式 ${run.autonomy_mode} · 计划 v${run.plan_version} · 风险 ${run.risk_level.ifBlank { "-" }} · 重试 ${run.retry_count} · 重新规划 ${run.replan_count}",
            color = MindFlowTextSecondary,
            style = MaterialTheme.typography.bodySmall,
        )
        Text(
            "预算已用：${run.budget_used?.toString() ?: "{}"} / 限制：${run.execution_budget?.toString() ?: "{}"}",
            color = MindFlowTextTertiary,
            style = MaterialTheme.typography.labelSmall,
        )
        if (run.error != null) {
            Text("错误：${run.error.toString().take(240)}", color = MindFlowRed, style = MaterialTheme.typography.bodySmall)
        }
        if (run.result != null) {
            Text("结果：${run.result.toString().take(300)}", color = MindFlowGreen, style = MaterialTheme.typography.bodySmall)
        }
        Spacer(Modifier.height(8.dp))
        OutlinedTextField(
            value = cancelReason,
            onValueChange = { cancelReason = it },
            label = { Text("取消/暂停原因（可选）") },
            modifier = Modifier.fillMaxWidth(),
            colors = glassTextFieldColors(),
        )
        Spacer(Modifier.height(8.dp))
        Row(
            modifier = Modifier.horizontalScroll(rememberScrollState()),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            Button(onClick = actions.refreshSelectedRun, enabled = !state.detailLoading) { Text("刷新详情") }
            OutlinedButton(
                onClick = { actions.pauseRun(run.id) },
                enabled = !busy && run.status in listOf("queued", "planning", "ready", "running", "retrying"),
            ) { Text(if (state.actionInFlight == "pause:${run.id}") "暂停中…" else "暂停") }
            OutlinedButton(
                onClick = { actions.resumeRun(run.id) },
                enabled = !busy && run.status == "paused",
            ) { Text("恢复") }
            OutlinedButton(
                onClick = { actions.replanRun(run.id) },
                enabled = !busy && run.status in listOf("ready", "running", "retrying", "planning"),
            ) { Text("重新规划") }
            Button(
                onClick = { actions.cancelRun(run.id, cancelReason) },
                enabled = !busy && run.status !in listOf("completed", "failed", "cancelled", "expired"),
                colors = ButtonDefaults.buttonColors(containerColor = MindFlowRed),
            ) { Text(if (state.actionInFlight == "cancel:${run.id}") "取消中…" else "取消运行") }
        }
        Spacer(Modifier.height(8.dp))
        Text("执行步骤", color = MindFlowText, fontWeight = FontWeight.SemiBold)
        val steps = run.active_plan?.steps?.ifEmpty { run.steps } ?: run.steps
        if (steps.isEmpty()) {
            EmptyHint("暂无步骤")
        } else {
            steps.forEach { step -> AgentStepCard(step) }
        }
        Spacer(Modifier.height(8.dp))
        Text("事件时间线", color = MindFlowText, fontWeight = FontWeight.SemiBold)
        if (state.events.isEmpty()) {
            EmptyHint("暂无事件")
        } else {
            state.events.forEach { event -> AgentEventRow(event) }
        }
    }
}

@Composable
private fun AgentEventRow(event: AgentEventDto) {
    Column(Modifier.fillMaxWidth().padding(vertical = 3.dp)) {
        Text(
            "#${event.sequence} ${event.event_type} · ${event.created_at}",
            color = MindFlowTextSecondary,
            style = MaterialTheme.typography.bodySmall,
        )
        if (event.payload_redacted != null && event.payload_redacted.toString() != "{}") {
            Text(
                event.payload_redacted.toString().take(180),
                color = MindFlowTextTertiary,
                style = MaterialTheme.typography.labelSmall,
            )
        }
    }
}

@Composable
private fun AgentApprovalTab(
    state: AgentUiState,
    actions: AgentActions,
    busy: Boolean,
    initialRejectReason: String,
) {
    var rejectReason by rememberSaveable { mutableStateOf(initialRejectReason) }
    MindFlowCard {
        Text("Approval Center", style = MaterialTheme.typography.titleMedium, color = MindFlowText)
        Text(
            "审批绑定具体工具、参数摘要与策略版本；批准前不会执行，参数变化后旧审批失效。",
            color = MindFlowTextSecondary,
            style = MaterialTheme.typography.bodySmall,
        )
        OutlinedTextField(
            value = rejectReason,
            onValueChange = { rejectReason = it },
            label = { Text("拒绝原因（可选）") },
            modifier = Modifier.fillMaxWidth(),
            colors = glassTextFieldColors(),
        )
    }
    if (state.approvals.isEmpty()) {
        MindFlowCard { EmptyHint("暂无审批请求") }
        return
    }
    state.approvals.forEach { approval ->
        AgentApprovalCard(approval, state, actions, busy, rejectReason)
    }
}

@Composable
private fun AgentApprovalCard(
    approval: AgentApprovalDto,
    state: AgentUiState,
    actions: AgentActions,
    busy: Boolean,
    rejectReason: String,
) {
    MindFlowCard {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(
                approval.operation_summary,
                color = MindFlowText,
                fontWeight = FontWeight.SemiBold,
                modifier = Modifier.weight(1f),
            )
            Chip(approval.risk_level, if (approval.risk_level == "L3") MindFlowRed else MindFlowAmber)
            Spacer(Modifier.width(4.dp))
            Chip(statusLabel(approval.status), statusColor(approval.status))
        }
        Text("工具：${approval.tool_name} · 运行 #${approval.agent_run_id} · 步骤 #${approval.agent_step_id}", color = MindFlowTextSecondary, style = MaterialTheme.typography.bodySmall)
        Text("原因：${approval.reason.ifBlank { "需要用户确认" }}", color = MindFlowTextSecondary, style = MaterialTheme.typography.bodySmall)
        Text("影响范围/参数摘要：${previewText(approval.input_preview)}", color = MindFlowTextTertiary, style = MaterialTheme.typography.labelSmall)
        Text(
            "策略版本 v${approval.policy_version} · 过期时间 ${approval.expires_at ?: "无"}",
            color = MindFlowTextTertiary,
            style = MaterialTheme.typography.labelSmall,
        )
        if (approval.status == "pending") {
            Spacer(Modifier.height(8.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(
                    onClick = { actions.approve(approval.id, "") },
                    enabled = !busy,
                ) { Text(if (state.actionInFlight == "approval:${approval.id}") "处理中…" else "批准执行") }
                OutlinedButton(
                    onClick = { actions.reject(approval.id, rejectReason) },
                    enabled = !busy,
                    colors = ButtonDefaults.outlinedButtonColors(contentColor = MindFlowRed),
                ) { Text("拒绝") }
            }
        }
    }
}

@Composable
private fun AgentToolsTab(
    state: AgentUiState,
    actions: AgentActions,
    busy: Boolean,
    initialGrantProjectIds: String,
    initialGrantWorkspaces: String,
) {
    var projectIds by rememberSaveable { mutableStateOf(initialGrantProjectIds) }
    var workspaces by rememberSaveable { mutableStateOf(initialGrantWorkspaces) }
    var maxRisk by rememberSaveable { mutableStateOf("L1") }
    var approvalMode by rememberSaveable { mutableStateOf("inherit") }
    MindFlowCard {
        Text("Tool Permissions", style = MaterialTheme.typography.titleMedium, color = MindFlowText)
        Text(
            "默认拒绝未授权工具；消息授权不等于工具执行授权。资源范围与风险上限由后端强制校验。",
            color = MindFlowTextSecondary,
            style = MaterialTheme.typography.bodySmall,
        )
        OutlinedTextField(
            value = projectIds,
            onValueChange = { projectIds = it },
            label = { Text("授权项目 ID（逗号分隔）") },
            modifier = Modifier.fillMaxWidth(),
            colors = glassTextFieldColors(),
        )
        OutlinedTextField(
            value = workspaces,
            onValueChange = { workspaces = it },
            label = { Text("授权工作区（逗号分隔）") },
            modifier = Modifier.fillMaxWidth(),
            colors = glassTextFieldColors(),
        )
        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            listOf("L0", "L1", "L2", "L3").forEach { risk ->
                FilterChip(selected = maxRisk == risk, onClick = { maxRisk = risk }, label = { Text(risk) })
            }
        }
        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            listOf("inherit" to "继承策略", "always" to "总是审批", "auto" to "自动").forEach { (value, label) ->
                FilterChip(selected = approvalMode == value, onClick = { approvalMode = value }, label = { Text(label) })
            }
        }
    }
    if (state.tools.isEmpty()) {
        MindFlowCard { EmptyHint("暂无已注册工具") }
        return
    }
    state.tools.forEach { tool ->
        val grant = state.grants.firstOrNull { it.tool_definition_id == tool.id }
        MindFlowCard {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(
                    "${tool.display_name}（${tool.tool_name}）",
                    color = MindFlowText,
                    fontWeight = FontWeight.SemiBold,
                    modifier = Modifier.weight(1f),
                )
                Chip(tool.risk_level, if (tool.risk_level == "L3") MindFlowRed else MindFlowAmber)
            }
            Text(tool.description, color = MindFlowTextSecondary, style = MaterialTheme.typography.bodySmall)
            Text(
                "分类 ${tool.category} · 超时 ${tool.timeout_seconds}s · 审批要求 ${if (tool.requires_approval) "是" else "按策略"}",
                color = MindFlowTextTertiary,
                style = MaterialTheme.typography.labelSmall,
            )
            if (grant == null) {
                Text("授权状态：未授权（默认拒绝）", color = MindFlowTextTertiary, style = MaterialTheme.typography.bodySmall)
                Spacer(Modifier.height(6.dp))
                Button(
                    onClick = {
                        actions.createGrant(
                            tool.tool_name,
                            parseIds(projectIds),
                            parseNames(workspaces),
                            maxRisk,
                            approvalMode,
                        )
                    },
                    enabled = !busy,
                ) { Text(if (state.actionInFlight == "grant_create:${tool.tool_name}") "授权中…" else "授权此工具") }
            } else {
                val stateText = when {
                    grant.revoked_at != null -> "已撤销"
                    !grant.enabled -> "已禁用"
                    else -> "已启用"
                }
                Text(
                    "授权状态：$stateText · 范围项目 ${grant.allowed_projects} · 工作区 ${grant.allowed_workspaces}",
                    color = if (grant.enabled && grant.revoked_at == null) MindFlowGreen else MindFlowRed,
                    style = MaterialTheme.typography.bodySmall,
                )
                Text(
                    "风险上限 ${grant.max_risk_level} · 审批模式 ${grant.approval_mode} · 有效期至 ${grant.expires_at ?: "长期"}",
                    color = MindFlowTextTertiary,
                    style = MaterialTheme.typography.labelSmall,
                )
                Spacer(Modifier.height(6.dp))
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    if (grant.revoked_at == null) {
                        OutlinedButton(
                            onClick = { actions.updateGrant(grant.id, !grant.enabled, null, null, null, null) },
                            enabled = !busy,
                        ) { Text(if (grant.enabled) "禁用" else "启用") }
                        OutlinedButton(
                            onClick = {
                                actions.updateGrant(
                                    grant.id,
                                    null,
                                    parseIds(projectIds),
                                    parseNames(workspaces),
                                    maxRisk,
                                    approvalMode,
                                )
                            },
                            enabled = !busy,
                        ) { Text("更新范围") }
                        Button(
                            onClick = { actions.revokeGrant(grant.id, "用户撤销") },
                            enabled = !busy,
                            colors = ButtonDefaults.buttonColors(containerColor = MindFlowRed),
                        ) { Text("撤销授权") }
                    }
                }
            }
        }
    }
}

@Composable
private fun AgentSettingsTab(
    state: AgentUiState,
    actions: AgentActions,
    busy: Boolean,
    policy: AgentPolicyDto?,
) {
    val version = policy?.version ?: 0
    var enabled by rememberSaveable(version) { mutableStateOf(policy?.enabled ?: true) }
    var autonomy by rememberSaveable(version) { mutableStateOf(policy?.autonomy_mode ?: "supervised") }
    var riskPolicy by rememberSaveable(version) { mutableStateOf(policy?.default_risk_policy ?: "auto_low") }
    var maxRisk by rememberSaveable(version) { mutableStateOf(policy?.max_risk_level ?: "L2") }
    var maxToolCalls by rememberSaveable(version) { mutableStateOf((policy?.max_tool_calls ?: 15).toString()) }
    var maxModelCalls by rememberSaveable(version) { mutableStateOf((policy?.max_model_calls ?: 8).toString()) }
    var maxTokens by rememberSaveable(version) { mutableStateOf((policy?.max_total_tokens ?: 20000).toString()) }
    var maxSeconds by rememberSaveable(version) { mutableStateOf((policy?.max_execution_seconds ?: 600).toString()) }
    var maxConcurrent by rememberSaveable(version) { mutableStateOf((policy?.profile?.max_concurrent_runs ?: 2).toString()) }
    var workspaces by rememberSaveable(version) { mutableStateOf((policy?.allowed_workspaces ?: emptyList()).joinToString(",")) }
    var proactive by rememberSaveable(version) { mutableStateOf(policy?.proactive_enabled ?: false) }

    MindFlowCard {
        Text("Agent Settings", style = MaterialTheme.typography.titleMedium, color = MindFlowText)
        Text(
            "策略版本 v${policy?.version ?: 0} · Kill Switch：${if (policy?.kill_switch == true) "已开启" else "未开启"}",
            color = if (policy?.kill_switch == true) MindFlowRed else MindFlowTextSecondary,
            style = MaterialTheme.typography.bodySmall,
        )
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            FilterChip(selected = enabled, onClick = { enabled = true }, label = { Text("启用 Agent") })
            FilterChip(selected = !enabled, onClick = { enabled = false }, label = { Text("停用 Agent") })
        }
        Text("自主模式", color = MindFlowTextSecondary, style = MaterialTheme.typography.labelMedium)
        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            listOf("assist", "supervised", "autonomous").forEach { mode ->
                FilterChip(selected = autonomy == mode, onClick = { autonomy = mode }, label = { Text(mode) })
            }
        }
        Text("默认风险策略", color = MindFlowTextSecondary, style = MaterialTheme.typography.labelMedium)
        Row(modifier = Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            listOf("approve_all", "auto_low", "approve_high", "deny_high").forEach { rp ->
                FilterChip(selected = riskPolicy == rp, onClick = { riskPolicy = rp }, label = { Text(rp) })
            }
        }
        Text("策略最大风险等级", color = MindFlowTextSecondary, style = MaterialTheme.typography.labelMedium)
        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            listOf("L0", "L1", "L2", "L3").forEach { risk ->
                FilterChip(selected = maxRisk == risk, onClick = { maxRisk = risk }, label = { Text(risk) })
            }
        }
        OutlinedTextField(
            value = workspaces,
            onValueChange = { workspaces = it },
            label = { Text("策略允许工作区（逗号分隔）") },
            modifier = Modifier.fillMaxWidth(),
            colors = glassTextFieldColors(),
        )
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            OutlinedTextField(
                value = maxToolCalls,
                onValueChange = { maxToolCalls = it },
                label = { Text("最大工具调用") },
                modifier = Modifier.weight(1f),
                colors = glassTextFieldColors(),
            )
            OutlinedTextField(
                value = maxConcurrent,
                onValueChange = { maxConcurrent = it },
                label = { Text("最大并发运行") },
                modifier = Modifier.weight(1f),
                colors = glassTextFieldColors(),
            )
        }
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            OutlinedTextField(
                value = maxModelCalls,
                onValueChange = { maxModelCalls = it },
                label = { Text("最大模型调用") },
                modifier = Modifier.weight(1f),
                colors = glassTextFieldColors(),
            )
            OutlinedTextField(
                value = maxTokens,
                onValueChange = { maxTokens = it },
                label = { Text("最大 Token") },
                modifier = Modifier.weight(1f),
                colors = glassTextFieldColors(),
            )
        }
        OutlinedTextField(
            value = maxSeconds,
            onValueChange = { maxSeconds = it },
            label = { Text("最大执行秒数") },
            modifier = Modifier.fillMaxWidth(),
            colors = glassTextFieldColors(),
        )
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            FilterChip(selected = proactive, onClick = { proactive = true }, label = { Text("主动执行开") })
            FilterChip(selected = !proactive, onClick = { proactive = false }, label = { Text("主动执行关") })
        }
        Spacer(Modifier.height(8.dp))
        Button(
            enabled = !busy,
            onClick = {
                actions.savePolicy(
                    AgentPolicyUpdateRequest(
                        enabled = enabled,
                        autonomy_mode = autonomy,
                        default_risk_policy = riskPolicy,
                        max_risk_level = maxRisk,
                        max_tool_calls = maxToolCalls.trim().toIntOrNull(),
                        max_model_calls = maxModelCalls.trim().toIntOrNull(),
                        max_total_tokens = maxTokens.trim().toIntOrNull(),
                        max_execution_seconds = maxSeconds.trim().toIntOrNull(),
                        max_concurrent_runs = maxConcurrent.trim().toIntOrNull(),
                        allowed_workspaces = parseNames(workspaces),
                        proactive_enabled = proactive,
                    )
                )
            },
        ) { Text(if (state.actionInFlight == "policy_save") "保存中…" else "保存设置") }
    }

    MindFlowCard {
        Text("Kill Switch（紧急停止）", color = MindFlowText, fontWeight = FontWeight.SemiBold)
        Text(
            "开启后立即取消所有活跃运行、阻止新工具调用与新运行；不会删除历史记录。",
            color = MindFlowTextSecondary,
            style = MaterialTheme.typography.bodySmall,
        )
        Spacer(Modifier.height(8.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Button(
                onClick = { actions.setKillSwitch(true, "用户在 Agent Center 开启") },
                enabled = !busy && policy?.kill_switch != true,
                colors = ButtonDefaults.buttonColors(containerColor = MindFlowRed),
            ) { Text("开启 Kill Switch") }
            OutlinedButton(
                onClick = { actions.setKillSwitch(false, "用户关闭 Kill Switch") },
                enabled = !busy && policy?.kill_switch == true,
            ) { Text("关闭 Kill Switch") }
        }
    }
}
