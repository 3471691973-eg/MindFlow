package com.mindflow.app.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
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
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.mindflow.app.data.model.Task
import com.mindflow.app.data.model.TaskStatus
import com.mindflow.app.ui.MindFlowViewModel
import com.mindflow.app.ui.components.GlassOutlinedButton
import com.mindflow.app.ui.components.*
import com.mindflow.app.ui.theme.*
import com.mindflow.app.util.timeAgo

private enum class ApprovalMode { APPROVE, REJECT }

// v4：审批页同样有醒目 Tab 筛选
private enum class ApprovalTab(val label: String) {
    APPROVE("待批准"),
    REVIEW("待审核"),
    DONE("已处理"),
}

@Composable
fun ApprovalsScreen(
    viewModel: MindFlowViewModel,
    onOpenTask: (String) -> Unit,
) {
    val tasks by viewModel.tasks.collectAsStateWithLifecycle()
    val approvals = tasks.filter { it.status == TaskStatus.WAITING_CONFIRMATION }
    val reviews = tasks.filter { it.status == TaskStatus.WAITING_REVIEW }
    val handled = tasks.filter { it.status in DONE_STATUSES }
    var tab by remember { mutableStateOf(ApprovalTab.APPROVE) }

    var dialogTask by remember { mutableStateOf<Task?>(null) }
    var mode by remember { mutableStateOf(ApprovalMode.APPROVE) }
    var note by remember { mutableStateOf("") }

    LazyColumn(
        contentPadding = PaddingValues(horizontal = 18.dp, vertical = 16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            Column {
                Text("等你拍板", fontSize = 28.sp, fontWeight = androidx.compose.ui.text.font.FontWeight.Bold, color = MindFlowText)
                Spacer(Modifier.height(4.dp))
                Text(
                    "${approvals.size} 个方案等你批准 · ${reviews.size} 个结果等你审核。批准前 AI 不会执行，执行完也要你审核才算数。",
                    fontSize = 13.sp,
                    color = MindFlowTextSecondary,
                )
                Spacer(Modifier.height(14.dp))
                FlowSteps(current = 2)
                Spacer(Modifier.height(16.dp))
                // 醒目分段 Tab + 数量角标
                SegmentedTabs(
                    labels = ApprovalTab.entries.map { it.label },
                    counts = listOf(approvals.size, reviews.size, handled.size),
                    selectedIndex = tab.ordinal,
                    onSelect = { tab = ApprovalTab.entries[it] },
                )
                Spacer(Modifier.height(10.dp))
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Icon(
                        Icons.Outlined.Shield,
                        contentDescription = null,
                        tint = MindFlowGreen,
                        modifier = Modifier.size(15.dp),
                    )
                    Spacer(Modifier.width(6.dp))
                    Text(
                        "默认不自动提交、推送、合并或部署，需要时单独二次确认。",
                        style = MaterialTheme.typography.labelSmall,
                        color = MindFlowTextTertiary,
                    )
                }
            }
        }
        if (tab == ApprovalTab.APPROVE) {
        item {
            SectionTitle(
                "待你授权 · ${approvals.size}",
                "授权只覆盖当前任务，不会扩散到其他仓库或历史任务。",
            )
        }

        if (approvals.isEmpty()) {
            item { EmptyHint("没有待授权的任务") }
        }

        items(approvals, key = { it.id }, contentType = { "approval" }) { task ->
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

        }
        if (tab == ApprovalTab.REVIEW) {
        item {
            SectionTitle(
                "待你审核 · ${reviews.size}",
                "测试通过只是验证证据，最终需要你确认差异与业务正确性。",
            )
        }

        if (reviews.isEmpty()) {
            item { EmptyHint("没有待审核的结果") }
        }

        items(reviews, key = { it.id }, contentType = { "review" }) { task ->
            ReviewCard(
                task = task,
                onOpen = { onOpenTask(task.id) },
                onQuickApprove = { viewModel.reviewTask(task.id, accept = true) },
            )
        }

        }
        if (tab == ApprovalTab.DONE) {
            item {
                SectionTitle(
                    "已处理 · ${handled.size}",
                    "已交付、失败或取消的任务，点开可回看记录。",
                )
            }
            if (handled.isEmpty()) {
                item { EmptyHint("还没有已处理的任务") }
            }
            items(handled, key = { it.id }, contentType = { "handled" }) { task ->
                TaskListItem(task = task, onClick = { onOpenTask(task.id) })
            }
        }

        item { Spacer(Modifier.height(12.dp)) }
    }

    val task = dialogTask
    if (task != null) {
        GlassAlertDialog(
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
    val confirmed = task.impacts.count { it.relation == com.mindflow.app.data.model.ImpactRelation.CONFIRMED }
    val grantedLabels = task.permissions.filter { it.granted }.take(4).joinToString("、") { it.label }
    MindFlowCard(onClick = onOpen) {
        Row(
            horizontalArrangement = Arrangement.spacedBy(6.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            SourceChip(task.source)
            RiskChip(task.risk)
            Spacer(Modifier.weight(1f))
            Text(timeAgo(task.updatedAt), style = MaterialTheme.typography.labelSmall, color = MindFlowTextTertiary)
        }
        Spacer(Modifier.height(10.dp))
        Text(task.title, style = MaterialTheme.typography.titleMedium, color = MindFlowText)
        Spacer(Modifier.height(4.dp))
        Text(
            task.summary,
            style = MaterialTheme.typography.bodySmall,
            color = MindFlowTextTertiary,
            maxLines = 2,
        )
        if (task.plan.isNotEmpty()) {
            Spacer(Modifier.height(10.dp))
            Text("方案步骤", style = MaterialTheme.typography.labelSmall, color = MindFlowTextTertiary)
            Spacer(Modifier.height(4.dp))
            task.plan.take(3).forEachIndexed { index, step ->
                Text(
                    "${index + 1}. ${step.title}",
                    style = MaterialTheme.typography.bodySmall,
                    color = MindFlowTextSecondary,
                    maxLines = 1,
                )
            }
            if (task.plan.size > 3) {
                Text("…共 ${task.plan.size} 步，点开看全部", style = MaterialTheme.typography.labelSmall, color = MindFlowTextTertiary)
            }
        }
        Spacer(Modifier.height(10.dp))
        Text(
            "影响 ${task.impacts.size} 项 · $confirmed 项有证据",
            style = MaterialTheme.typography.labelSmall,
            color = MindFlowTextTertiary,
        )
        if (grantedLabels.isNotBlank()) {
            Spacer(Modifier.height(4.dp))
            Text(
                "授权范围：$grantedLabels",
                style = MaterialTheme.typography.labelSmall,
                color = MindFlowTextTertiary,
                maxLines = 2,
            )
        }
        Spacer(Modifier.height(12.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(7.dp)) {
            Button(
                onClick = onApprove,
                modifier = Modifier.weight(1.4f).height(50.dp), // v6: 主决策按钮更宽更醒目
                colors = ButtonDefaults.buttonColors(
                    containerColor = MindFlowCyan,
                    contentColor = Color.White,
                ),
            ) { Text("批准方案", fontSize = 14.sp) }
            GlassOutlinedButton(onClick = onReject, modifier = Modifier.weight(1f).height(50.dp)) {
                Text("打回", fontSize = 14.sp)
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
            GlassOutlinedButton(onClick = onOpen, modifier = Modifier.weight(1f)) {
                Text("查看证据", fontSize = 12.sp)
            }
            Button(
                onClick = onQuickApprove,
                modifier = Modifier.weight(1f).height(48.dp),
                colors = ButtonDefaults.buttonColors(
                    containerColor = MindFlowCyan,
                    contentColor = Color.White,
                ),
            ) { Text("快速通过", fontSize = 11.sp) }
        }
    }
}
