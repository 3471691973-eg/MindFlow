package com.mindflow.app.ui.screens

import android.widget.Toast
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Add
import androidx.compose.material.icons.outlined.Search
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.mindflow.app.data.model.SourceType
import com.mindflow.app.data.model.Task
import com.mindflow.app.data.model.TaskStatus
import com.mindflow.app.ui.MindFlowViewModel
import com.mindflow.app.ui.components.EmptyHint
import com.mindflow.app.ui.components.MintFilterChip
import com.mindflow.app.ui.components.SectionTitle
import com.mindflow.app.ui.components.SegmentedTabs
import com.mindflow.app.ui.components.TaskEditorSheet
import com.mindflow.app.ui.components.TaskListItem
import com.mindflow.app.ui.theme.MindFlowBg
import com.mindflow.app.ui.theme.MindFlowLineSoft
import com.mindflow.app.ui.theme.MindFlowMint
import com.mindflow.app.ui.theme.MindFlowText
import com.mindflow.app.ui.theme.MindFlowTextSecondary
import com.mindflow.app.ui.theme.MindFlowTextTertiary

// v4：Tab 筛选醒目可见，文案与总裁口径一致（待批准/执行中/待审核/已完成）
private enum class TaskFilter(val label: String) {
    ALL("全部"),
    APPROVAL("待批准"),
    ACTIVE("执行中"),
    REVIEW("待审核"),
    DONE("已完成"),
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun TasksScreen(
    viewModel: MindFlowViewModel,
    onOpenTask: (String) -> Unit,
) {
    val context = LocalContext.current
    val tasks by viewModel.tasks.collectAsStateWithLifecycle()
    val projects by viewModel.projects.collectAsStateWithLifecycle()
    var filter by remember { mutableStateOf(TaskFilter.ALL) }
    var sourceFilter by remember { mutableStateOf<SourceType?>(null) }
    var query by remember { mutableStateOf("") }
    var showAddDialog by remember { mutableStateOf(false) }

    // 等你决定的排最前：待批准 > 待审核 > 执行中 > 其他
    fun decisionRank(task: Task): Int = when (task.status) {
        TaskStatus.WAITING_CONFIRMATION -> 0
        TaskStatus.WAITING_REVIEW -> 1
        TaskStatus.RUNNING, TaskStatus.VERIFYING -> 2
        TaskStatus.FAILED -> 3
        else -> 4
    }
    // 任务很多时：状态 Tab + 来源 + 关键词三重筛选，先过滤再排序
    val filtered = tasks
        .filter { matchesFilter(it, filter) }
        .filter { sourceFilter == null || it.source == sourceFilter }
        .filter {
            query.isBlank() ||
                it.title.contains(query, ignoreCase = true) ||
                it.summary.contains(query, ignoreCase = true) ||
                it.project.contains(query, ignoreCase = true)
        }
        .sortedWith(compareBy<Task> { decisionRank(it) }.thenByDescending { it.updatedAt })
    val waitingApproval = tasks.count { it.status == TaskStatus.WAITING_CONFIRMATION }
    val waitingReview = tasks.count { it.status == TaskStatus.WAITING_REVIEW }
    val running = tasks.count { it.status == TaskStatus.RUNNING || it.status == TaskStatus.VERIFYING }

    Column(Modifier.fillMaxSize()) {
        // 头部：大标题 + 一行状态，不再套卡片，留白说话
        Column(Modifier.padding(start = 20.dp, end = 20.dp, top = 8.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(
                    "任务",
                    fontSize = 28.sp,
                    fontWeight = FontWeight.Bold,
                    color = MindFlowText,
                    modifier = Modifier.weight(1f),
                )
                Row(
                    modifier = Modifier
                        .clip(RoundedCornerShape(50))
                        .background(MindFlowMint, RoundedCornerShape(50))
                        .clickable { showAddDialog = true }
                        .padding(horizontal = 14.dp, vertical = 10.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Icon(
                        Icons.Outlined.Add,
                        contentDescription = "新建待办",
                        tint = Color.White,
                        modifier = Modifier.size(15.dp),
                    )
                    Spacer(Modifier.width(2.dp))
                    Text("新建", color = Color.White, fontSize = 13.sp, fontWeight = FontWeight.Medium)
                }
            }
            Spacer(Modifier.height(4.dp))
            Text(
                "$waitingApproval 个等你批准 · $waitingReview 个等你审核 · $running 个执行中",
                fontSize = 13.sp,
                color = MindFlowTextSecondary,
            )
            Spacer(Modifier.height(16.dp))
            // 醒目分段 Tab：等宽铺满 + 数量角标，一眼看见、一点就切
            SegmentedTabs(
                labels = TaskFilter.entries.map { it.label },
                counts = TaskFilter.entries.map { f -> tasks.count { matchesFilter(it, f) } },
                selectedIndex = filter.ordinal,
                onSelect = { filter = TaskFilter.entries[it] },
            )
            Spacer(Modifier.height(10.dp))
            // 搜索框：任务多时直接找
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(12.dp))
                    .background(Color.White, RoundedCornerShape(12.dp))
                    .padding(horizontal = 12.dp, vertical = 12.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Icon(
                    Icons.Outlined.Search,
                    contentDescription = null,
                    tint = MindFlowTextTertiary,
                    modifier = Modifier.size(17.dp),
                )
                Spacer(Modifier.width(8.dp))
                Box(Modifier.weight(1f)) {
                    if (query.isEmpty()) {
                        Text("搜索任务、项目…", fontSize = 14.sp, color = MindFlowTextTertiary)
                    }
                    BasicTextField(
                        value = query,
                        onValueChange = { query = it },
                        singleLine = true,
                        textStyle = TextStyle(fontSize = 14.sp, color = MindFlowText),
                        cursorBrush = SolidColor(MindFlowMint),
                        modifier = Modifier.fillMaxWidth(),
                    )
                }
            }
            Spacer(Modifier.height(10.dp))
            // 来源筛选（次级）：横滑小 chip
            Row(
                modifier = Modifier.horizontalScroll(rememberScrollState()),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                MintFilterChip(
                    text = "全部来源",
                    selected = sourceFilter == null,
                    onClick = { sourceFilter = null },
                )
                listOf(SourceType.DINGTALK, SourceType.FEISHU, SourceType.GITHUB, SourceType.USER)
                    .forEach { source ->
                        MintFilterChip(
                            text = source.label,
                            selected = sourceFilter == source,
                            onClick = { sourceFilter = if (sourceFilter == source) null else source },
                        )
                    }
            }
            Spacer(Modifier.height(6.dp))
            Text(
                "共 ${filtered.size} 个任务",
                style = MaterialTheme.typography.labelSmall,
                color = MindFlowTextTertiary,
            )
        }

        LazyColumn(
            contentPadding = PaddingValues(start = 16.dp, end = 16.dp, top = 8.dp, bottom = 16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
            modifier = Modifier.weight(1f),
        ) {
            if (filtered.isEmpty()) {
                item(contentType = "empty") {
                    EmptyHint(
                        if (query.isNotBlank()) "没有找到「$query」相关的任务，换个关键词试试"
                        else "没有符合当前筛选的任务",
                    )
                }
            }

            if (filter == TaskFilter.ALL) {
                val groups = listOf(
                    "等你批准方案" to filtered.filter { it.status == TaskStatus.WAITING_CONFIRMATION },
                    "等你审核结果" to filtered.filter { it.status == TaskStatus.WAITING_REVIEW },
                    "正在执行" to filtered.filter {
                        it.status == TaskStatus.RUNNING || it.status == TaskStatus.VERIFYING
                    },
                    "其他任务" to filtered.filter {
                        it.status != TaskStatus.WAITING_CONFIRMATION &&
                            it.status != TaskStatus.WAITING_REVIEW &&
                            it.status != TaskStatus.RUNNING &&
                            it.status != TaskStatus.VERIFYING
                    },
                )
                groups.forEach { (title, groupTasks) ->
                    if (groupTasks.isNotEmpty()) {
                        // 分组吸顶：长列表滚动时知道自己在哪一组
                        stickyHeader(key = "header-$title", contentType = "header") {
                            Box(
                                Modifier
                                    .fillMaxWidth()
                                    .background(MindFlowBg)
                                    .padding(vertical = 6.dp),
                            ) {
                                SectionTitle("$title · ${groupTasks.size}")
                            }
                        }
                        items(groupTasks, key = { it.id }, contentType = { "task" }) { task ->
                            TaskListItem(task = task, onClick = { onOpenTask(task.id) })
                        }
                    }
                }
            } else {
                items(filtered, key = { it.id }, contentType = { "task" }) { task ->
                    TaskListItem(task = task, onClick = { onOpenTask(task.id) })
                }
            }
        }
    }

    if (showAddDialog) {
        TaskEditorSheet(
            projects = projects,
            onDismiss = { showAddDialog = false },
            onSave = { title, description, project, priority, dueAt ->
                Toast.makeText(context, "待办已创建", Toast.LENGTH_SHORT).show()
                viewModel.addTask(title, description, project, priority, dueAt) { id ->
                    showAddDialog = false
                    onOpenTask(id)
                }
            },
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
