package com.mindflow.app.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Add
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.mindflow.app.data.model.Task
import com.mindflow.app.data.model.TaskStatus
import com.mindflow.app.ui.MindFlowViewModel
import com.mindflow.app.ui.components.EmptyHint
import com.mindflow.app.ui.components.TaskListItem
import com.mindflow.app.ui.theme.MindFlowCyan
import com.mindflow.app.ui.theme.MindFlowInk
import com.mindflow.app.ui.theme.MindFlowMint
import com.mindflow.app.ui.theme.MindFlowLineSoft
import com.mindflow.app.ui.theme.MindFlowSurface
import com.mindflow.app.ui.theme.MindFlowText
import com.mindflow.app.ui.theme.MindFlowTextSecondary
import com.mindflow.app.ui.theme.MindFlowTextTertiary

private enum class TaskFilter(val label: String) {
    ALL("全部"),
    APPROVAL("待确认"),
    ACTIVE("进行中"),
    REVIEW("待审核"),
    DONE("已结束"),
}

@Composable
fun TasksScreen(
    viewModel: MindFlowViewModel,
    onOpenTask: (String) -> Unit,
) {
    val tasks by viewModel.tasks.collectAsStateWithLifecycle()
    var filter by remember { mutableStateOf(TaskFilter.ALL) }
    var showAddDialog by remember { mutableStateOf(false) }
    var newTitle by remember { mutableStateOf("") }

    val filtered = tasks
        .filter { matchesFilter(it, filter) }
        .sortedByDescending { it.updatedAt }

    LazyColumn(
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text("TODAY / TASKS", style = MaterialTheme.typography.labelSmall, color = MindFlowCyan)
                    Spacer(Modifier.height(5.dp))
                    Text("任务", style = MaterialTheme.typography.headlineLarge, color = MindFlowText)
                    Spacer(Modifier.height(6.dp))
                    Text(
                        "AI 从消息中提取，先确认再创建。",
                        style = MaterialTheme.typography.bodyMedium,
                        color = MindFlowTextSecondary,
                    )
                }
                Box(
                    modifier = Modifier
                        .size(46.dp)
                        .background(MindFlowMint, CircleShape)
                        .clickable { showAddDialog = true },
                    contentAlignment = Alignment.Center,
                ) {
                    Icon(Icons.Outlined.Add, contentDescription = "新建任务", tint = MindFlowInk, modifier = Modifier.size(22.dp))
                }
            }
        }

        item {
            Column {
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
                Spacer(Modifier.height(4.dp))
                Text(
                    "共 ${filtered.size} 个任务 · 待确认 ${tasks.count { it.status == TaskStatus.WAITING_CONFIRMATION }} · 执行中 ${tasks.count { it.status in ACTIVE_STATUSES }}",
                    style = MaterialTheme.typography.labelSmall,
                    color = MindFlowTextTertiary,
                    modifier = Modifier.padding(top = 4.dp),
                )
            }
        }

        if (filtered.isEmpty()) {
            item { EmptyHint("没有符合当前筛选的任务") }
        }

        items(filtered, key = { it.id }) { task ->
            TaskListItem(task = task, onClick = { onOpenTask(task.id) })
        }

        item { Spacer(Modifier.height(10.dp)) }
    }

    if (showAddDialog) {
        AlertDialog(
            onDismissRequest = { showAddDialog = false },
            title = { Text("新建任务") },
            text = {
                OutlinedTextField(
                    value = newTitle,
                    onValueChange = { newTitle = it },
                    modifier = Modifier.fillMaxWidth(),
                    placeholder = { Text("例如：补充退款接口的兼容性测试") },
                    singleLine = true,
                    colors = OutlinedTextFieldDefaults.colors(
                        focusedBorderColor = MindFlowMint,
                        unfocusedBorderColor = MindFlowLineSoft,
                        cursorColor = MindFlowMint,
                    ),
                )
            },
            confirmButton = {
                TextButton(
                    onClick = {
                        if (newTitle.isNotBlank()) {
                            viewModel.addTask(newTitle.trim()) { id ->
                                showAddDialog = false
                                newTitle = ""
                                onOpenTask(id)
                            }
                        }
                    },
                ) { Text("创建", color = MindFlowMint) }
            },
            dismissButton = {
                TextButton(onClick = { showAddDialog = false }) {
                    Text("取消", color = MindFlowTextTertiary)
                }
            },
            containerColor = MindFlowSurface,
        )
    }
}

private fun matchesFilter(task: Task, filter: TaskFilter): Boolean = when (filter) {
    TaskFilter.ALL -> true
    TaskFilter.APPROVAL -> task.status == TaskStatus.WAITING_CONFIRMATION
    TaskFilter.ACTIVE -> task.status in ACTIVE_STATUSES
    TaskFilter.REVIEW -> task.status == TaskStatus.WAITING_REVIEW
    TaskFilter.DONE -> task.status in DONE_STATUSES
}
