package com.mindflow.app.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Add
import androidx.compose.material.icons.outlined.Refresh
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.mindflow.app.data.remote.dto.BackendTaskDto
import com.mindflow.app.data.remote.dto.EvidenceMessageDto
import com.mindflow.app.ui.MindFlowViewModel
import com.mindflow.app.ui.components.EmptyHint
import com.mindflow.app.ui.components.MindFlowCard
import com.mindflow.app.ui.components.glassTextFieldColors
import com.mindflow.app.ui.theme.MindFlowAmber
import com.mindflow.app.ui.theme.MindFlowCyan
import com.mindflow.app.ui.theme.MindFlowMint
import com.mindflow.app.ui.theme.MindFlowRed
import com.mindflow.app.ui.theme.MindFlowSurface
import com.mindflow.app.ui.theme.MindFlowSurfaceHigh
import com.mindflow.app.ui.theme.MindFlowText
import com.mindflow.app.ui.theme.MindFlowTextSecondary
import com.mindflow.app.ui.theme.MindFlowTextTertiary
import com.mindflow.app.util.WorkbenchFormat

private enum class TaskFilter(val label: String, val status: String?) {
    ALL("全部", null),
    TODO("待办", "todo"),
    DOING("进行中", "doing"),
    SUGGESTED("待确认", "suggested"),
    DONE("已完成", "done"),
    CANCELLED("已取消", "cancelled"),
}

@Composable
fun TasksScreen(viewModel: MindFlowViewModel) {
    val state by viewModel.intelligence.collectAsStateWithLifecycle()
    LaunchedEffect(Unit) {
        viewModel.refreshBackendTasks()
    }
    TasksContent(
        state = state,
        onRefresh = { viewModel.refreshBackendTasks() },
        onLoadDetail = { viewModel.loadTaskDetail(it) },
        onClearDetail = { viewModel.clearTaskDetail() },
        onClearMessage = { viewModel.clearTaskMessage() },
        onCreate = { title, description, priority, dueExpression ->
            viewModel.createBackendTask(title, description, priority, dueExpression)
        },
        onConfirmTask = { viewModel.confirmBackendTask(it) },
        onUpdateStatus = { id, status -> viewModel.updateTaskStatus(id, status) },
        onComplete = { viewModel.completeBackendTask(it) },
    )
}

@Composable
fun TasksContent(
    state: com.mindflow.app.data.repository.IntelligenceUiState,
    onRefresh: () -> Unit = {},
    onLoadDetail: (Long) -> Unit = {},
    onClearDetail: () -> Unit = {},
    onClearMessage: () -> Unit = {},
    onCreate: (String, String, String, String) -> Unit = { _, _, _, _ -> },
    onConfirmTask: (Long) -> Unit = {},
    onUpdateStatus: (Long, String) -> Unit = { _, _ -> },
    onComplete: (Long) -> Unit = {},
    initialShowCreate: Boolean = false,
) {
    var filter by remember { mutableStateOf(TaskFilter.ALL) }
    var showCreate by remember { mutableStateOf(initialShowCreate) }

    val filtered = state.backendTasks
        .filter { filter.status == null || it.status == filter.status }
        .sortedByDescending { it.updated_at }

    LazyColumn(
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            Column {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) {
                        Text(
                            "任务",
                            style = MaterialTheme.typography.titleMedium,
                            color = MindFlowText,
                            fontWeight = FontWeight.SemiBold,
                        )
                        Text(
                            "数据来源：MindFlow 后端正式任务（共 ${state.backendTasks.size} 条）",
                            style = MaterialTheme.typography.labelSmall,
                            color = MindFlowTextTertiary,
                        )
                    }
                    OutlinedButton(
                        onClick = { onRefresh() },
                        enabled = !state.tasksLoading,
                    ) {
                        Icon(
                            Icons.Outlined.Refresh,
                            contentDescription = null,
                            modifier = Modifier.size(16.dp),
                        )
                        Spacer(Modifier.width(4.dp))
                        Text("刷新")
                    }
                    Spacer(Modifier.width(8.dp))
                    Row(
                        modifier = Modifier
                            .background(MindFlowMint, RoundedCornerShape(50))
                            .clickable { showCreate = true }
                            .padding(horizontal = 12.dp, vertical = 8.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Icon(
                            Icons.Outlined.Add,
                            contentDescription = "新建任务",
                            tint = Color.White,
                            modifier = Modifier.size(15.dp),
                        )
                        Spacer(Modifier.width(2.dp))
                        Text(
                            "新建",
                            color = Color.White,
                            fontSize = 12.sp,
                            fontWeight = FontWeight.Medium,
                        )
                    }
                }
                Spacer(Modifier.height(10.dp))
                Row(
                    modifier = Modifier.horizontalScroll(rememberScrollState()),
                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                ) {
                    TaskFilter.entries.forEach { item ->
                        FilterChip(
                            selected = filter == item,
                            onClick = { filter = item },
                            label = { Text(item.label) },
                            colors = FilterChipDefaults.filterChipColors(
                                selectedContainerColor = MindFlowCyan.copy(alpha = 0.16f),
                                selectedLabelColor = MindFlowCyan,
                                labelColor = MindFlowTextTertiary,
                                containerColor = MindFlowSurface,
                            ),
                        )
                    }
                }
                Spacer(Modifier.height(8.dp))
                Text(
                    "当前筛选 ${filtered.size} 条",
                    style = MaterialTheme.typography.labelSmall,
                    color = MindFlowTextTertiary,
                )
            }
        }

        state.tasksError?.let { error ->
            item {
                MindFlowCard {
                    Text("任务加载/操作失败：$error", color = MindFlowRed, fontSize = 12.sp)
                    Spacer(Modifier.height(6.dp))
                    OutlinedButton(onClick = { onRefresh() }) { Text("重试") }
                }
            }
        }
        state.taskMessage?.let { message ->
            item {
                Text(message, color = MindFlowMint, fontSize = 12.sp)
            }
        }
        if (state.tasksLoading && state.backendTasks.isEmpty()) {
            item {
                Box(Modifier.fillMaxWidth().padding(24.dp), contentAlignment = Alignment.Center) {
                    Column(horizontalAlignment = Alignment.CenterHorizontally) {
                        CircularProgressIndicator(color = MindFlowMint)
                        Spacer(Modifier.height(8.dp))
                        Text("正在加载任务…", style = MaterialTheme.typography.bodySmall, color = MindFlowTextTertiary)
                    }
                }
            }
        }
        if (!state.tasksLoading && state.backendTasks.isEmpty() && state.tasksError == null) {
            item { EmptyHint("暂无任务。可以在智能工作台采纳 AI 任务候选，或点击右上角新建。") }
        }
        if (state.backendTasks.isNotEmpty() && filtered.isEmpty()) {
            item { EmptyHint("没有符合当前筛选条件的任务") }
        }

        items(filtered, key = { it.id }) { task ->
            BackendTaskCard(
                task = task,
                onClick = { onLoadDetail(task.id) },
            )
        }
        item { Spacer(Modifier.height(8.dp)) }
    }

    // Task detail + evidence + actions
    if (state.taskDetailLoading || state.selectedTaskDetail != null || state.taskDetailError != null) {
        AlertDialog(
            onDismissRequest = { onClearDetail() },
            title = { Text("任务详情") },
            text = {
                Column(
                    modifier = Modifier.verticalScroll(rememberScrollState()),
                    verticalArrangement = Arrangement.spacedBy(6.dp),
                ) {
                    if (state.taskDetailLoading) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            CircularProgressIndicator(modifier = Modifier.size(18.dp), strokeWidth = 2.dp)
                            Spacer(Modifier.width(8.dp))
                            Text("正在加载任务详情…")
                        }
                    }
                    state.taskDetailError?.let { error ->
                        Text("加载失败：$error", color = MindFlowRed)
                        OutlinedButton(onClick = { state.selectedTaskDetail?.let { onLoadDetail(it.id) } }) {
                            Text("重试")
                        }
                    }
                    state.selectedTaskDetail?.let { task ->
                        Text(task.title, style = MaterialTheme.typography.titleMedium, color = MindFlowText)
                        Text(
                            "状态：${WorkbenchFormat.taskStatusLabel(task.status)} · 优先级：${WorkbenchFormat.priorityLabel(task.priority)}",
                            style = MaterialTheme.typography.bodySmall,
                            color = MindFlowTextSecondary,
                        )
                        Text(
                            "负责人：${WorkbenchFormat.assigneeLabel(task.assignee_type, task.assignee_name)}",
                            style = MaterialTheme.typography.bodySmall,
                            color = MindFlowTextSecondary,
                        )
                        Text(
                            "截止：${WorkbenchFormat.dueLabel(task.due_expression, task.due_at)}（精度 ${task.due_precision}）",
                            style = MaterialTheme.typography.bodySmall,
                            color = MindFlowTextSecondary,
                        )
                        Text(
                            "关联项目：${task.project_name ?: "未关联"}",
                            style = MaterialTheme.typography.bodySmall,
                            color = MindFlowTextSecondary,
                        )
                        Text(
                            "来源：${task.source}${if (task.ai_generated) "（AI 分析生成）" else ""} · 置信度 ${(task.confidence * 100).toInt()}%",
                            style = MaterialTheme.typography.bodySmall,
                            color = MindFlowTextSecondary,
                        )
                        Text(
                            "创建时间：${task.created_at} · 更新时间：${task.updated_at}",
                            style = MaterialTheme.typography.labelSmall,
                            color = MindFlowTextTertiary,
                        )
                        if (task.description.isNotBlank()) {
                            Text("描述", style = MaterialTheme.typography.labelMedium, color = MindFlowTextTertiary)
                            Text(task.description, style = MaterialTheme.typography.bodySmall, color = MindFlowTextSecondary)
                        }
                        Text("证据来源消息", style = MaterialTheme.typography.labelMedium, color = MindFlowTextTertiary)
                        if (state.selectedTaskEvidence.isEmpty()) {
                            Text(
                                if (task.source_message_id != null) "来源消息 #${task.source_message_id}（当前无法加载正文）"
                                else "无关联证据消息",
                                style = MaterialTheme.typography.bodySmall,
                                color = MindFlowTextTertiary,
                            )
                        } else {
                            state.selectedTaskEvidence.forEach { message ->
                                EvidenceMessageCard(message)
                            }
                        }
                        Spacer(Modifier.height(6.dp))
                        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                            when (task.status) {
                                "suggested" -> Button(
                                    onClick = { onConfirmTask(task.id) },
                                    enabled = !state.taskActionBusy,
                                    colors = ButtonDefaults.buttonColors(containerColor = MindFlowMint, contentColor = Color.White),
                                ) { Text("确认") }
                                "todo" -> {
                                    OutlinedButton(
                                        onClick = { onUpdateStatus(task.id, "doing") },
                                        enabled = !state.taskActionBusy,
                                    ) { Text("开始") }
                                    Button(
                                        onClick = { onComplete(task.id) },
                                        enabled = !state.taskActionBusy,
                                        colors = ButtonDefaults.buttonColors(containerColor = MindFlowMint, contentColor = Color.White),
                                    ) { Text("完成") }
                                }
                                "doing" -> {
                                    OutlinedButton(
                                        onClick = { onUpdateStatus(task.id, "todo") },
                                        enabled = !state.taskActionBusy,
                                    ) { Text("暂停") }
                                    Button(
                                        onClick = { onComplete(task.id) },
                                        enabled = !state.taskActionBusy,
                                        colors = ButtonDefaults.buttonColors(containerColor = MindFlowMint, contentColor = Color.White),
                                    ) { Text("完成") }
                                }
                            }
                            if (task.status in setOf("suggested", "todo", "doing")) {
                                OutlinedButton(
                                    onClick = { onUpdateStatus(task.id, "cancelled") },
                                    enabled = !state.taskActionBusy,
                                ) { Text("取消任务") }
                            }
                        }
                    }
                }
            },
            confirmButton = {
                TextButton(onClick = { onClearDetail() }) { Text("关闭") }
            },
            dismissButton = {
                TextButton(onClick = { onClearMessage() }) { Text("清除提示") }
            },
            containerColor = MindFlowSurface,
        )
    }

    if (showCreate) {
        CreateTaskDialog(
            busy = state.taskActionBusy,
            onDismiss = { showCreate = false },
            onCreate = { title, description, priority, dueExpression ->
                onCreate(title, description, priority, dueExpression)
                showCreate = false
            },
        )
    }
}

@Composable
private fun BackendTaskCard(
    task: BackendTaskDto,
    onClick: () -> Unit,
) {
    MindFlowCard(onClick = onClick) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(
                task.title,
                style = MaterialTheme.typography.titleMedium,
                color = MindFlowText,
                modifier = Modifier.weight(1f),
            )
            Text(
                WorkbenchFormat.taskStatusLabel(task.status),
                style = MaterialTheme.typography.labelSmall,
                color = if (task.status == "cancelled") MindFlowRed else MindFlowCyan,
            )
        }
        Spacer(Modifier.height(6.dp))
        Text(
            "${WorkbenchFormat.priorityLabel(task.priority)} · ${WorkbenchFormat.assigneeLabel(task.assignee_type, task.assignee_name)}",
            style = MaterialTheme.typography.labelSmall,
            color = MindFlowTextSecondary,
        )
        if (task.due_expression.isNotBlank() || task.due_at != null) {
            Text(
                "截止：${WorkbenchFormat.dueLabel(task.due_expression, task.due_at)}",
                style = MaterialTheme.typography.labelSmall,
                color = MindFlowTextTertiary,
            )
        }
        Row(verticalAlignment = Alignment.CenterVertically) {
            if (task.ai_generated) {
                Text(
                    "AI 生成 · 置信度 ${(task.confidence * 100).toInt()}%",
                    style = MaterialTheme.typography.labelSmall,
                    color = MindFlowAmber,
                    modifier = Modifier.weight(1f),
                )
            } else {
                Text(
                    "来源：${task.source}",
                    style = MaterialTheme.typography.labelSmall,
                    color = MindFlowTextTertiary,
                    modifier = Modifier.weight(1f),
                )
            }
            task.project_name?.let {
                Text(
                    "项目：$it",
                    style = MaterialTheme.typography.labelSmall,
                    color = MindFlowTextTertiary,
                )
            }
        }
        if (task.source_message_id != null) {
            Text(
                "证据消息：#${task.source_message_id}",
                style = MaterialTheme.typography.labelSmall,
                color = MindFlowTextTertiary,
            )
        }
    }
}

@Composable
private fun EvidenceMessageCard(message: EvidenceMessageDto) {
    Column(
        Modifier
            .fillMaxWidth()
            .background(MindFlowSurfaceHigh, RoundedCornerShape(8.dp))
            .padding(8.dp),
    ) {
        Text(
            "${message.conversation_title?.ifBlank { message.conversation_id } ?: message.conversation_id ?: "会话"} · " +
                (message.sender_name ?: "未知发送者") + " · " + (message.sent_at ?: message.received_at),
            style = MaterialTheme.typography.labelSmall,
            color = MindFlowTextTertiary,
        )
        Spacer(Modifier.height(2.dp))
        Text(
            message.content,
            style = MaterialTheme.typography.bodySmall,
            color = MindFlowTextSecondary,
        )
        if (message.is_edited || message.is_recalled) {
            Text(
                listOf(
                    if (message.is_edited) "已编辑" else "",
                    if (message.is_recalled) "已撤回" else "",
                ).filter { it.isNotBlank() }.joinToString(" · "),
                style = MaterialTheme.typography.labelSmall,
                color = MindFlowAmber,
            )
        }
    }
}

@Composable
fun CreateTaskForm(
    initialTitle: String = "",
    initialDescription: String = "",
    initialPriority: String = "medium",
    initialDueExpression: String = "",
    busy: Boolean = false,
    onCreate: (String, String, String, String) -> Unit,
    onCancel: () -> Unit,
) {
    var title by remember { mutableStateOf(initialTitle) }
    var description by remember { mutableStateOf(initialDescription) }
    var priority by remember { mutableStateOf(initialPriority) }
    var dueExpression by remember { mutableStateOf(initialDueExpression) }

    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        OutlinedTextField(
            value = title,
            onValueChange = { title = it },
            label = { Text("标题") },
            singleLine = true,
            modifier = Modifier.fillMaxWidth(),
            colors = glassTextFieldColors(),
        )
        OutlinedTextField(
            value = description,
            onValueChange = { description = it },
            label = { Text("描述（可选）") },
            minLines = 2,
            modifier = Modifier.fillMaxWidth(),
            colors = glassTextFieldColors(),
        )
        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            listOf("low", "medium", "high").forEach { item ->
                FilterChip(
                    selected = priority == item,
                    onClick = { priority = item },
                    label = { Text(WorkbenchFormat.priorityLabel(item)) },
                    colors = FilterChipDefaults.filterChipColors(
                        selectedContainerColor = MindFlowMint.copy(alpha = 0.16f),
                        selectedLabelColor = MindFlowMint,
                    ),
                )
            }
        }
        OutlinedTextField(
            value = dueExpression,
            onValueChange = { dueExpression = it },
            label = { Text("截止时间表达（可选）") },
            singleLine = true,
            modifier = Modifier.fillMaxWidth(),
            colors = glassTextFieldColors(),
        )
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            TextButton(onClick = onCancel, enabled = !busy) { Text("取消", color = MindFlowTextTertiary) }
            Button(
                onClick = { onCreate(title, description, priority, dueExpression) },
                enabled = !busy && title.isNotBlank(),
                colors = ButtonDefaults.buttonColors(containerColor = MindFlowMint, contentColor = Color.White),
            ) { Text("创建") }
        }
    }
}

@Composable
private fun CreateTaskDialog(
    busy: Boolean,
    onDismiss: () -> Unit,
    onCreate: (String, String, String, String) -> Unit,
) {
    androidx.compose.ui.window.Dialog(onDismissRequest = { if (!busy) onDismiss() }) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .background(MindFlowSurface, RoundedCornerShape(24.dp))
                .padding(20.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            Text("新建任务", style = MaterialTheme.typography.titleMedium, color = MindFlowText)
            CreateTaskForm(
                busy = busy,
                onCreate = { title, description, priority, due -> onCreate(title, description, priority, due) },
                onCancel = onDismiss,
            )
        }
    }
}
