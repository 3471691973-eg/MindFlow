package com.mindflow.app.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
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
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.CheckCircle
import androidx.compose.material.icons.outlined.Shield
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.mindflow.app.data.model.Task
import com.mindflow.app.data.model.TaskStatus
import com.mindflow.app.ui.MindFlowViewModel
import com.mindflow.app.ui.components.*
import com.mindflow.app.ui.theme.*
import com.mindflow.app.util.timeAgo

private enum class ApprovalMode { APPROVE, REJECT }

@Composable
fun ApprovalsScreen(
    viewModel: MindFlowViewModel,
    onOpenTask: (String) -> Unit,
) {
    val tasks by viewModel.tasks.collectAsStateWithLifecycle()
    val approvals = tasks.filter { it.status == TaskStatus.WAITING_CONFIRMATION }
    val reviews = tasks.filter { it.status == TaskStatus.WAITING_REVIEW }

    var dialogTask by remember { mutableStateOf<Task?>(null) }
    var mode by remember { mutableStateOf(ApprovalMode.APPROVE) }
    var note by remember { mutableStateOf("") }

    LazyColumn(
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            Text("Permission Engine", style = MaterialTheme.typography.labelSmall, color = MindFlowCyan)
            Spacer(Modifier.height(5.dp))
            Text("审批中心", style = MaterialTheme.typography.headlineLarge, color = MindFlowText)
            Spacer(Modifier.height(6.dp))
            Text(
                "每个任务执行前都需要明确的权限范围。审批结果会写入任务审计记录。",
                style = MaterialTheme.typography.bodyMedium,
                color = MindFlowTextSecondary,
            )
        }

        item {
            MindFlowCard {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Icon(
                        Icons.Outlined.Shield,
                        contentDescription = null,
                        tint = MindFlowGreen,
                        modifier = Modifier.size(18.dp),
                    )
                    Spacer(Modifier.width(8.dp))
                    Column {
                        Text("默认安全边界", style = MaterialTheme.typography.titleMedium, color = MindFlowText)
                        Text(
                            "不自动提交、推送、合并、部署或迁移数据；需要时单独二次确认。",
                            style = MaterialTheme.typography.labelSmall,
                            color = MindFlowTextTertiary,
                        )
                    }
                }
            }
        }

        item {
            SectionTitle(
                "待你授权 · ${approvals.size}",
                "授权只覆盖当前任务，不会扩散到其他仓库或历史任务。",
            )
        }

        if (approvals.isEmpty()) {
            item { EmptyHint("没有待授权的任务") }
        }

        items(approvals, key = { it.id }) { task ->
            ApprovalCard(
                task = task,
                onOpen = { onOpenTask(task.id) },
                onApprove = {
                    dialogTask = task
                    mode = ApprovalMode.APPROVE
                },
                onReject = {
                    note = ""
                    dialogTask = task
                    mode = ApprovalMode.REJECT
                },
            )
        }

        item {
            Spacer(Modifier.height(4.dp))
            SectionTitle(
                "待你审核 · ${reviews.size}",
                "测试通过只是验证证据，最终需要你确认差异与业务正确性。",
            )
        }

        if (reviews.isEmpty()) {
            item { EmptyHint("没有待审核的结果") }
        }

        items(reviews, key = { it.id }) { task ->
            ReviewCard(
                task = task,
                onOpen = { onOpenTask(task.id) },
                onQuickApprove = { viewModel.reviewTask(task.id, accept = true) },
            )
        }

        item { Spacer(Modifier.height(12.dp)) }
    }

    val task = dialogTask
    if (task != null) {
        AlertDialog(
            onDismissRequest = { dialogTask = null },
            title = {
                Text(if (mode == ApprovalMode.APPROVE) "确认任务计划与权限" else "拒绝授权")
            },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    Text(
                        task.title,
                        style = MaterialTheme.typography.titleMedium,
                        color = MindFlowText,
                    )
                    if (mode == ApprovalMode.APPROVE) {
                        Text(
                            "请求的权限范围：",
                            style = MaterialTheme.typography.labelSmall,
                            color = MindFlowTextTertiary,
                        )
                        task.permissions.filter { it.granted }.forEach { permission ->
                            Text(
                                "✓ ${permission.label}",
                                color = MindFlowGreen,
                                fontSize = 12.sp,
                            )
                        }
                        Text(
                            "默认不提交、不推送、不部署。影响分析中的推测项需人工判断。",
                            style = MaterialTheme.typography.labelSmall,
                            color = MindFlowAmber,
                        )
                    } else {
                        OutlinedTextField(
                            value = note,
                            onValueChange = { note = it },
                            label = { Text("拒绝原因（可选）") },
                            minLines = 2,
                            modifier = Modifier.fillMaxWidth(),
                            colors = glassTextFieldColors(),
                        )
                    }
                }
            },
            confirmButton = {
                Button(
                    onClick = {
                        if (mode == ApprovalMode.APPROVE) {
                            viewModel.approveTask(task.id)
                        } else {
                            viewModel.rejectTask(task.id, note)
                        }
                        dialogTask = null
                    },
                    colors = ButtonDefaults.buttonColors(
                        containerColor = if (mode == ApprovalMode.APPROVE) MindFlowCyan else MindFlowRed,
                        contentColor = if (mode == ApprovalMode.APPROVE) MindFlowBg else MindFlowText,
                    ),
                ) {
                    Text(if (mode == ApprovalMode.APPROVE) "确认授权" else "确认拒绝")
                }
            },
            dismissButton = {
                TextButton(onClick = { dialogTask = null }) { Text("返回") }
            },
            containerColor = MindFlowSurface,
        )
    }
}

@Composable
private fun ApprovalCard(
    task: Task,
    onOpen: () -> Unit,
    onApprove: () -> Unit,
    onReject: () -> Unit,
) {
    MindFlowCard(onClick = onOpen) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            SourceChip(task.source)
            Spacer(Modifier.width(5.dp))
            PriorityChip(task.priority)
            Spacer(Modifier.width(5.dp))
            RiskChip(task.risk)
            Spacer(Modifier.weight(1f))
            Text(task.id, style = MaterialTheme.typography.labelSmall, color = MindFlowTextTertiary)
        }
        Spacer(Modifier.height(8.dp))
        Text(task.title, style = MaterialTheme.typography.titleMedium, color = MindFlowText)
        Spacer(Modifier.height(4.dp))
        Text(
            task.summary,
            style = MaterialTheme.typography.bodySmall,
            color = MindFlowTextTertiary,
            maxLines = 2,
        )
        Spacer(Modifier.height(10.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            Chip("${task.plan.size} 步计划", MindFlowViolet)
            Chip("${task.impacts.size} 项影响", MindFlowCyan)
            Chip("${task.impacts.count { it.relation == com.mindflow.app.data.model.ImpactRelation.CONFIRMED }} 项有证据", MindFlowGreen)
        }
        Spacer(Modifier.height(8.dp))
        Text(
            "授权范围",
            style = MaterialTheme.typography.labelSmall,
            color = MindFlowTextTertiary,
        )
        Spacer(Modifier.height(4.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(5.dp)) {
            task.permissions.filter { it.granted }.take(4).forEach { permission ->
                Chip(permission.label, MindFlowGreen)
            }
            task.permissions.filterNot { it.granted }.take(2).forEach { permission ->
                Chip(permission.label, MindFlowTextTertiary)
            }
        }
        Spacer(Modifier.height(10.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(7.dp)) {
            Button(
                onClick = onApprove,
                modifier = Modifier.weight(1f),
                colors = ButtonDefaults.buttonColors(
                    containerColor = MindFlowCyan,
                    contentColor = MindFlowBg,
                ),
            ) { Text("审核并授权", fontSize = 12.sp) }
            OutlinedButton(onClick = onReject, modifier = Modifier.weight(1f)) {
                Text("拒绝", fontSize = 12.sp)
            }
        }
    }
}

@Composable
private fun ReviewCard(
    task: Task,
    onOpen: () -> Unit,
    onQuickApprove: () -> Unit,
) {
    MindFlowCard(onClick = onOpen) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Icon(
                Icons.Outlined.CheckCircle,
                contentDescription = null,
                tint = MindFlowViolet,
                modifier = Modifier.size(18.dp),
            )
            Spacer(Modifier.width(7.dp))
            Text(task.title, style = MaterialTheme.typography.titleMedium, color = MindFlowText, modifier = Modifier.weight(1f))
            Text(task.id, style = MaterialTheme.typography.labelSmall, color = MindFlowTextTertiary)
        }
        Spacer(Modifier.height(6.dp))
        Text(
            task.execution?.stats?.let {
                "${it.files} 个文件 · +${it.additions}/-${it.deletions} · ${it.passed}/${it.tests} 项测试通过"
            } ?: "证据已回传，等待审核",
            style = MaterialTheme.typography.bodySmall,
            color = MindFlowTextTertiary,
        )
        Spacer(Modifier.height(8.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(7.dp)) {
            OutlinedButton(onClick = onOpen, modifier = Modifier.weight(1f)) {
                Text("查看证据", fontSize = 12.sp)
            }
            Button(
                onClick = onQuickApprove,
                modifier = Modifier.weight(1f),
                colors = ButtonDefaults.buttonColors(
                    containerColor = MindFlowCyan,
                    contentColor = MindFlowInk,
                ),
            ) { Text("快速通过", fontSize = 11.sp) }
        }
    }
}
