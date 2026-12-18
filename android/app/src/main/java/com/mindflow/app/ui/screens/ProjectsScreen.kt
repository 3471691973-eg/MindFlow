package com.mindflow.app.ui.screens

import androidx.compose.foundation.background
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
import com.mindflow.app.data.remote.dto.AIInsightDto
import com.mindflow.app.data.remote.dto.BackendProjectDto
import com.mindflow.app.data.remote.dto.BackendTaskDto
import com.mindflow.app.data.remote.dto.EvidenceReferenceDto
import com.mindflow.app.data.remote.dto.TaskCandidateDto
import com.mindflow.app.ui.MindFlowViewModel
import com.mindflow.app.ui.components.Chip
import com.mindflow.app.ui.components.EmptyHint
import com.mindflow.app.ui.components.MindFlowCard
import com.mindflow.app.ui.components.glassTextFieldColors
import com.mindflow.app.ui.theme.MindFlowAmber
import com.mindflow.app.ui.theme.MindFlowMint
import com.mindflow.app.ui.theme.MindFlowRed
import com.mindflow.app.ui.theme.MindFlowSurface
import com.mindflow.app.ui.theme.MindFlowSurfaceHigh
import com.mindflow.app.ui.theme.MindFlowText
import com.mindflow.app.ui.theme.MindFlowTextSecondary
import com.mindflow.app.ui.theme.MindFlowTextTertiary
import com.mindflow.app.util.WorkbenchFormat

@Composable
fun ProjectsScreen(viewModel: MindFlowViewModel) {
    val state by viewModel.intelligence.collectAsStateWithLifecycle()
    LaunchedEffect(Unit) {
        viewModel.loadProjects()
    }
    ProjectsContent(
        state = state,
        onRefresh = { viewModel.loadProjects() },
        onOpenProject = { viewModel.loadProjectFeed(it) },
        onCloseFeed = { viewModel.clearProjectFeed() },
        onClearMessage = { viewModel.clearProjectMessage() },
        onCreate = { name, description, keywords ->
            viewModel.createProject(name, description, keywords)
        },
    )
}

@Composable
fun ProjectsContent(
    state: com.mindflow.app.data.repository.IntelligenceUiState,
    onRefresh: () -> Unit = {},
    onOpenProject: (Long) -> Unit = {},
    onCloseFeed: () -> Unit = {},
    onClearMessage: () -> Unit = {},
    onCreate: (String, String, List<String>) -> Unit = { _, _, _ -> },
) {
    var showCreate by remember { mutableStateOf(false) }

    LazyColumn(
        contentPadding = PaddingValues(horizontal = 18.dp, vertical = 16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text(
                        "项目管理",
                        style = MaterialTheme.typography.titleMedium,
                        color = MindFlowText,
                        fontWeight = FontWeight.SemiBold,
                    )
                    Text(
                        "数据来源：MindFlow 后端项目 API（共 ${state.projects.size} 个）",
                        style = MaterialTheme.typography.labelSmall,
                        color = MindFlowTextTertiary,
                    )
                }
                OutlinedButton(
                    onClick = { onRefresh() },
                    enabled = !state.projectsLoading,
                ) {
                    Icon(Icons.Outlined.Refresh, contentDescription = null, modifier = Modifier.size(16.dp))
                    Spacer(Modifier.width(4.dp))
                    Text("刷新")
                }
                Spacer(Modifier.width(8.dp))
                Button(
                    onClick = { showCreate = true },
                    enabled = !state.projectActionBusy,
                    colors = ButtonDefaults.buttonColors(containerColor = MindFlowMint, contentColor = Color.White),
                ) {
                    Icon(Icons.Outlined.Add, contentDescription = null, modifier = Modifier.size(15.dp))
                    Spacer(Modifier.width(3.dp))
                    Text("新建")
                }
            }
        }

        state.projectsError?.let { error ->
            item {
                MindFlowCard {
                    Text("项目加载/操作失败：$error", color = MindFlowRed, fontSize = 12.sp)
                    Spacer(Modifier.height(6.dp))
                    OutlinedButton(onClick = { onRefresh() }) { Text("重试") }
                }
            }
        }
        state.projectMessage?.let { message ->
            item { Text(message, color = MindFlowMint, fontSize = 12.sp) }
        }
        if (state.projectsLoading && state.projects.isEmpty()) {
            item {
                Box(Modifier.fillMaxWidth().padding(24.dp), contentAlignment = Alignment.Center) {
                    Column(horizontalAlignment = Alignment.CenterHorizontally) {
                        CircularProgressIndicator(color = MindFlowMint)
                        Spacer(Modifier.height(8.dp))
                        Text("正在加载项目…", style = MaterialTheme.typography.bodySmall, color = MindFlowTextTertiary)
                    }
                }
            }
        }
        if (!state.projectsLoading && state.projects.isEmpty() && state.projectsError == null) {
            item { EmptyHint("暂无项目。点击右上角新建项目，AI 分析会自动关联相关项目。") }
        }
        items(state.projects, key = { it.id }) { project ->
            ProjectCard(
                project = project,
                onClick = { onOpenProject(project.id) },
            )
        }
        item { Spacer(Modifier.height(8.dp)) }
    }

    if (state.detailLoading || state.selectedProjectFeed != null) {
        AlertDialog(
            onDismissRequest = { onCloseFeed() },
            title = {
                Text("项目动态 · ${state.selectedProjectFeed?.project?.name ?: "加载中…"}")
            },
            text = {
                Column(
                    modifier = Modifier.verticalScroll(rememberScrollState()),
                    verticalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    if (state.detailLoading) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            CircularProgressIndicator(modifier = Modifier.size(18.dp), strokeWidth = 2.dp)
                            Spacer(Modifier.width(8.dp))
                            Text("正在加载项目动态…")
                        }
                    }
                    state.selectedProjectFeed?.let { feed ->
                        val project = feed.project
                        Text(project.name, style = MaterialTheme.typography.titleMedium, color = MindFlowText)
                        Text(
                            "状态：${WorkbenchFormat.projectStatusLabel(project.status)} · 创建时间：${project.created_at}",
                            style = MaterialTheme.typography.labelSmall,
                            color = MindFlowTextTertiary,
                        )
                        if (project.description.isNotBlank()) {
                            Text(project.description, style = MaterialTheme.typography.bodySmall, color = MindFlowTextSecondary)
                        }
                        if (project.goals.isNotBlank()) {
                            Text("目标：${project.goals}", style = MaterialTheme.typography.bodySmall, color = MindFlowTextSecondary)
                        }
                        if (project.keywords.isNotEmpty()) {
                            Text(
                                "关键词：${project.keywords.joinToString("、")}",
                                style = MaterialTheme.typography.labelSmall,
                                color = MindFlowTextTertiary,
                            )
                        }
                        Text(
                            "AI 洞察 ${feed.insights.size} · 任务候选 ${feed.task_candidates.size} · 关联任务 ${feed.tasks.size}",
                            style = MaterialTheme.typography.labelSmall,
                            color = MindFlowTextTertiary,
                        )
                        Text("项目进展与洞察", style = MaterialTheme.typography.labelMedium, color = MindFlowTextTertiary)
                        if (feed.insights.isEmpty()) {
                            Text("暂无关联洞察", style = MaterialTheme.typography.bodySmall, color = MindFlowTextTertiary)
                        }
                        feed.insights.take(10).forEach { insight ->
                            ProjectInsightRow(insight)
                        }
                        Text("任务候选", style = MaterialTheme.typography.labelMedium, color = MindFlowTextTertiary)
                        if (feed.task_candidates.isEmpty()) {
                            Text("暂无关联任务候选", style = MaterialTheme.typography.bodySmall, color = MindFlowTextTertiary)
                        }
                        feed.task_candidates.take(10).forEach { candidate ->
                            ProjectCandidateRow(candidate)
                        }
                        Text("关联任务", style = MaterialTheme.typography.labelMedium, color = MindFlowTextTertiary)
                        if (feed.tasks.isEmpty()) {
                            Text("暂无关联任务", style = MaterialTheme.typography.bodySmall, color = MindFlowTextTertiary)
                        }
                        feed.tasks.take(10).forEach { task ->
                            ProjectTaskRow(task)
                        }
                    }
                }
            },
            confirmButton = {
                TextButton(onClick = { onCloseFeed() }) { Text("关闭") }
            },
            dismissButton = {
                TextButton(onClick = { onClearMessage() }) { Text("清除提示") }
            },
            containerColor = MindFlowSurface,
        )
    }

    if (showCreate) {
        CreateProjectDialog(
            busy = state.projectActionBusy,
            onDismiss = { showCreate = false },
            onCreate = { name, description, keywords ->
                onCreate(name, description, keywords)
                showCreate = false
            },
        )
    }
}

@Composable
private fun ProjectCard(
    project: BackendProjectDto,
    onClick: () -> Unit,
) {
    MindFlowCard(onClick = onClick) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Box(
                Modifier
                    .size(46.dp)
                    .background(
                        if (project.status == "active") MindFlowMint else MindFlowSurfaceHigh,
                        RoundedCornerShape(14.dp),
                    ),
                contentAlignment = Alignment.Center,
            ) {
                Text(
                    project.name.take(1),
                    color = if (project.status == "active") Color.White else MindFlowTextSecondary,
                    fontSize = 20.sp,
                )
            }
            Spacer(Modifier.width(10.dp))
            Column(Modifier.weight(1f)) {
                Text(project.name, style = MaterialTheme.typography.titleMedium, color = MindFlowText)
                Text(
                    "创建于 ${project.created_at}",
                    style = MaterialTheme.typography.labelSmall,
                    color = MindFlowTextTertiary,
                )
            }
            Chip(
                WorkbenchFormat.projectStatusLabel(project.status),
                if (project.status == "active") MindFlowMint else MindFlowTextSecondary,
            )
        }
        if (project.description.isNotBlank()) {
            Spacer(Modifier.height(8.dp))
            Text(
                project.description,
                style = MaterialTheme.typography.bodySmall,
                color = MindFlowTextSecondary,
                maxLines = 3,
            )
        }
        if (project.keywords.isNotEmpty()) {
            Spacer(Modifier.height(8.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                project.keywords.take(4).forEach { keyword ->
                    Chip(keyword, MindFlowTextSecondary)
                }
            }
        }
    }
}

@Composable
private fun ProjectInsightRow(insight: AIInsightDto) {
    Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
        Text(
            "[${WorkbenchFormat.insightKindLabel(insight.kind)}] ${insight.title}",
            style = MaterialTheme.typography.bodyMedium,
            color = MindFlowText,
        )
        if (insight.content.isNotBlank()) {
            Text(insight.content, style = MaterialTheme.typography.bodySmall, color = MindFlowTextSecondary)
        }
        Text(
            "${WorkbenchFormat.confidenceLabel(insight.confidence_level)} · ${(insight.confidence * 100).toInt()}% · 证据 ${insight.evidence_count} 条",
            style = MaterialTheme.typography.labelSmall,
            color = MindFlowTextTertiary,
        )
        ProjectEvidenceList(insight.evidence)
        Spacer(Modifier.height(4.dp))
    }
}

@Composable
private fun ProjectCandidateRow(candidate: TaskCandidateDto) {
    Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
        Text(
            "[${WorkbenchFormat.candidateActionLabel(candidate.action)}] ${candidate.title}",
            style = MaterialTheme.typography.bodyMedium,
            color = MindFlowText,
        )
        Text(
            "${WorkbenchFormat.candidateStatusLabel(candidate.status)} · ${WorkbenchFormat.confidenceLabel(candidate.confidence_level)}",
            style = MaterialTheme.typography.labelSmall,
            color = MindFlowTextTertiary,
        )
        ProjectEvidenceList(candidate.evidence)
        Spacer(Modifier.height(4.dp))
    }
}

@Composable
private fun ProjectTaskRow(task: BackendTaskDto) {
    Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
        Text(
            "${task.title}（${WorkbenchFormat.taskStatusLabel(task.status)}）",
            style = MaterialTheme.typography.bodyMedium,
            color = MindFlowText,
        )
        Text(
            "${WorkbenchFormat.priorityLabel(task.priority)} · ${WorkbenchFormat.assigneeLabel(task.assignee_type, task.assignee_name)} · 截止 ${WorkbenchFormat.dueLabel(task.due_expression, task.due_at)}",
            style = MaterialTheme.typography.labelSmall,
            color = MindFlowTextTertiary,
        )
        Spacer(Modifier.height(4.dp))
    }
}

@Composable
private fun ProjectEvidenceList(evidence: List<EvidenceReferenceDto>) {
    evidence.take(3).forEach { ref ->
        val message = ref.message
        Column(
            Modifier
                .fillMaxWidth()
                .background(MindFlowSurfaceHigh, RoundedCornerShape(8.dp))
                .padding(6.dp),
        ) {
            Text(
                "${message.sender_name ?: "未知发送者"} · ${message.sent_at ?: message.received_at}",
                style = MaterialTheme.typography.labelSmall,
                color = MindFlowTextTertiary,
            )
            Text(
                message.content,
                style = MaterialTheme.typography.bodySmall,
                color = MindFlowTextSecondary,
            )
        }
    }
}

@Composable
private fun CreateProjectDialog(
    busy: Boolean,
    onDismiss: () -> Unit,
    onCreate: (String, String, List<String>) -> Unit,
) {
    var name by remember { mutableStateOf("") }
    var description by remember { mutableStateOf("") }
    var keywords by remember { mutableStateOf("") }

    AlertDialog(
        onDismissRequest = { if (!busy) onDismiss() },
        title = { Text("新建项目") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedTextField(
                    value = name,
                    onValueChange = { name = it },
                    label = { Text("项目名称") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                    colors = glassTextFieldColors(),
                )
                OutlinedTextField(
                    value = description,
                    onValueChange = { description = it },
                    label = { Text("项目描述（可选）") },
                    minLines = 2,
                    modifier = Modifier.fillMaxWidth(),
                    colors = glassTextFieldColors(),
                )
                OutlinedTextField(
                    value = keywords,
                    onValueChange = { keywords = it },
                    label = { Text("关键词（逗号分隔）") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                    colors = glassTextFieldColors(),
                )
            }
        },
        confirmButton = {
            Button(
                onClick = {
                    val parsed = keywords.split(",", "，")
                        .map { it.trim() }
                        .filter { it.isNotEmpty() }
                    onCreate(name, description, parsed)
                },
                enabled = !busy && name.isNotBlank(),
                colors = ButtonDefaults.buttonColors(containerColor = MindFlowMint, contentColor = Color.White),
            ) { Text("创建") }
        },
        dismissButton = {
            TextButton(onClick = onDismiss, enabled = !busy) { Text("取消") }
        },
        containerColor = MindFlowSurface,
    )
}
