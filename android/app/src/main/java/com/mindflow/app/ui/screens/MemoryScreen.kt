package com.mindflow.app.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.horizontalScroll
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
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Add
import androidx.compose.material.icons.outlined.DeleteOutline
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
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
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.mindflow.app.data.model.MemoryCategory
import com.mindflow.app.data.model.MemoryItem
import com.mindflow.app.data.model.MemoryStatus
import com.mindflow.app.ui.MindFlowViewModel
import com.mindflow.app.ui.components.*
import com.mindflow.app.ui.theme.*
import com.mindflow.app.util.timeAgo

/**
 * 记忆中心。数据来自 /api/v1/memory/entries/，按后端分类与状态展示；
 * 新增 / 删除都会写回服务端，不在本地伪造记忆。
 */
@Composable
fun MemoryScreen(viewModel: MindFlowViewModel) {
    val memories by viewModel.memories.collectAsStateWithLifecycle()
    val memoryBusy by viewModel.memoryBusy.collectAsStateWithLifecycle()
    val memoryError by viewModel.memoryError.collectAsStateWithLifecycle()

    var categoryFilter by remember { mutableStateOf<MemoryCategory?>(null) }
    var addOpen by remember { mutableStateOf(false) }
    var deleting by remember { mutableStateOf<MemoryItem?>(null) }
    var draft by remember { mutableStateOf("") }
    var draftCategory by remember { mutableStateOf(MemoryCategory.PREFERENCE) }

    val filtered = memories.filter { categoryFilter == null || it.category == categoryFilter }
    val activeCount = memories.count { it.status == MemoryStatus.ACTIVE }
    val archivedCount = memories.count {
        it.status == MemoryStatus.ARCHIVED || it.status == MemoryStatus.SUPERSEDED
    }
    val expiredCount = memories.count { it.status == MemoryStatus.EXPIRED }

    LazyColumn(
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text(
                        "Memory Engine · 服务端长期记忆",
                        style = MaterialTheme.typography.labelSmall,
                        color = MindFlowCyan,
                    )
                    Spacer(Modifier.height(5.dp))
                    Text("记忆中心", style = MaterialTheme.typography.headlineLarge, color = MindFlowText)
                }
                Button(
                    onClick = {
                        draft = ""
                        addOpen = true
                    },
                    colors = ButtonDefaults.buttonColors(
                        containerColor = MindFlowCyan,
                        contentColor = MindFlowBg,
                    ),
                ) {
                    Icon(Icons.Outlined.Add, contentDescription = null, modifier = Modifier.size(16.dp))
                    Spacer(Modifier.width(4.dp))
                    Text("添加", fontSize = 12.sp)
                }
            }
            Spacer(Modifier.height(6.dp))
            Text(
                "记忆保存在后端并按账号隔离；每条记忆保留分类、来源、时间与可信度。",
                style = MaterialTheme.typography.bodyMedium,
                color = MindFlowTextSecondary,
            )
        }

        item {
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                StatTile("有效记忆", activeCount.toString(), "参与检索", MindFlowGreen, Modifier.weight(1f))
                StatTile("已归档", archivedCount.toString(), "不再注入", MindFlowAmber, Modifier.weight(1f))
                StatTile("已过期", expiredCount.toString(), "待清理", MindFlowTextTertiary, Modifier.weight(1f))
            }
        }

        memoryError?.takeIf { it.isNotBlank() }?.let { error ->
            item {
                Text(
                    error,
                    color = MindFlowRed,
                    fontSize = 12.sp,
                    modifier = Modifier
                        .fillMaxWidth()
                        .background(MindFlowRed.copy(alpha = 0.10f), RoundedCornerShape(10.dp))
                        .padding(horizontal = 12.dp, vertical = 10.dp),
                )
            }
        }

        item {
            Row(
                modifier = Modifier.horizontalScroll(rememberScrollState()),
                horizontalArrangement = Arrangement.spacedBy(6.dp),
            ) {
                FilterChip(
                    selected = categoryFilter == null,
                    onClick = { categoryFilter = null },
                    label = { Text("全部") },
                    colors = FilterChipDefaults.filterChipColors(
                        selectedContainerColor = MindFlowCyan.copy(alpha = 0.16f),
                        selectedLabelColor = MindFlowCyan,
                        labelColor = MindFlowTextTertiary,
                        containerColor = MindFlowSurface,
                    ),
                )
                MemoryCategory.entries.forEach { category ->
                    FilterChip(
                        selected = categoryFilter == category,
                        onClick = { categoryFilter = category },
                        label = { Text(category.label) },
                        colors = FilterChipDefaults.filterChipColors(
                            selectedContainerColor = MindFlowCyan.copy(alpha = 0.16f),
                            selectedLabelColor = MindFlowCyan,
                            labelColor = MindFlowTextTertiary,
                            containerColor = MindFlowSurface,
                        ),
                    )
                }
            }
        }

        if (memoryBusy && memories.isEmpty()) {
            item {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(vertical = 24.dp),
                    horizontalArrangement = Arrangement.Center,
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    CircularProgressIndicator(
                        modifier = Modifier.size(18.dp),
                        strokeWidth = 2.dp,
                        color = MindFlowCyan,
                    )
                    Spacer(Modifier.width(8.dp))
                    Text("正在加载记忆…", color = MindFlowTextTertiary, fontSize = 11.sp)
                }
            }
        } else if (filtered.isEmpty()) {
            item {
                MindFlowCard {
                    Text(
                        if (memories.isEmpty()) {
                            "还没有长期记忆。与 AI 对话后会自动提取，也可以点击右上角手动添加。"
                        } else {
                            "当前分类下没有记忆。"
                        },
                        style = MaterialTheme.typography.bodySmall,
                        color = MindFlowTextSecondary,
                    )
                }
            }
        }

        items(filtered, key = { it.id }) { memory ->
            MemoryCard(memory = memory, onDelete = { deleting = memory })
        }

        item { Spacer(Modifier.height(10.dp)) }
    }

    if (addOpen) {
        AlertDialog(
            onDismissRequest = { addOpen = false },
            title = { Text("添加长期记忆") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(9.dp)) {
                    OutlinedTextField(
                        value = draft,
                        onValueChange = { draft = it },
                        label = { Text("记忆内容") },
                        placeholder = { Text("例如：退款金额以实付金额为准…") },
                        minLines = 3,
                        modifier = Modifier.fillMaxWidth(),
                        colors = glassTextFieldColors(),
                    )
                    Text("分类", style = MaterialTheme.typography.labelSmall, color = MindFlowTextTertiary)
                    Row(
                        modifier = Modifier.horizontalScroll(rememberScrollState()),
                        horizontalArrangement = Arrangement.spacedBy(5.dp),
                    ) {
                        MemoryCategory.entries.forEach { category ->
                            FilterChip(
                                selected = draftCategory == category,
                                onClick = { draftCategory = category },
                                label = { Text(category.label, fontSize = 10.sp) },
                                colors = FilterChipDefaults.filterChipColors(
                                    selectedContainerColor = MindFlowCyan.copy(alpha = 0.16f),
                                    selectedLabelColor = MindFlowCyan,
                                    labelColor = MindFlowTextTertiary,
                                    containerColor = MindFlowSurface,
                                ),
                            )
                        }
                    }
                    Text(
                        "记忆会写入后端并参与后续对话检索，请确保内容不包含敏感凭证。",
                        style = MaterialTheme.typography.labelSmall,
                        color = MindFlowTextTertiary,
                    )
                }
            },
            confirmButton = {
                Button(
                    onClick = {
                        if (draft.isNotBlank()) {
                            viewModel.addMemory(draft.trim(), draftCategory)
                            addOpen = false
                        }
                    },
                    enabled = draft.isNotBlank() && !memoryBusy,
                    colors = ButtonDefaults.buttonColors(
                        containerColor = MindFlowCyan,
                        contentColor = MindFlowBg,
                    ),
                ) { Text("保存到后端") }
            },
            dismissButton = {
                TextButton(onClick = { addOpen = false }) { Text("取消") }
            },
            containerColor = MindFlowSurface,
        )
    }

    deleting?.let { memory ->
        AlertDialog(
            onDismissRequest = { deleting = null },
            title = { Text("删除这条记忆？") },
            text = {
                Column {
                    Text(memory.content, style = MaterialTheme.typography.bodySmall, color = MindFlowTextSecondary)
                    Spacer(Modifier.height(4.dp))
                    Text(
                        "删除会在服务端执行软删除，之后不再参与检索；此操作无法在客户端撤销。",
                        style = MaterialTheme.typography.labelSmall,
                        color = MindFlowTextTertiary,
                    )
                }
            },
            confirmButton = {
                Button(
                    onClick = {
                        viewModel.deleteMemory(memory.id)
                        deleting = null
                    },
                    colors = ButtonDefaults.buttonColors(containerColor = MindFlowRed),
                ) { Text("确认删除") }
            },
            dismissButton = { TextButton(onClick = { deleting = null }) { Text("取消") } },
            containerColor = MindFlowSurface,
        )
    }
}

@Composable
private fun MemoryCard(memory: MemoryItem, onDelete: () -> Unit) {
    MindFlowCard {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Chip(memory.category?.label ?: memory.kind.label, memoryKindColor(memory.kind))
            Spacer(Modifier.width(5.dp))
            Chip(
                memory.status.label,
                when (memory.status) {
                    MemoryStatus.ACTIVE -> MindFlowGreen
                    MemoryStatus.CONFLICT -> MindFlowAmber
                    MemoryStatus.ARCHIVED, MemoryStatus.SUPERSEDED -> MindFlowAmber
                    MemoryStatus.EXPIRED -> MindFlowTextTertiary
                },
            )
            Spacer(Modifier.weight(1f))
            Text(memory.id, style = MaterialTheme.typography.labelSmall, color = MindFlowTextTertiary)
            IconButton(onClick = onDelete, modifier = Modifier.size(28.dp)) {
                Icon(
                    Icons.Outlined.DeleteOutline,
                    contentDescription = "删除记忆",
                    tint = MindFlowTextTertiary,
                    modifier = Modifier.size(15.dp),
                )
            }
        }
        Spacer(Modifier.height(6.dp))
        Text(memory.content, style = MaterialTheme.typography.bodyMedium, color = MindFlowTextSecondary)
        Spacer(Modifier.height(8.dp))
        LinearProgressIndicator(
            progress = { memory.credibility },
            modifier = Modifier
                .fillMaxWidth()
                .height(3.dp),
            color = if (memory.credibility > 0.85f) {
                MindFlowGreen
            } else if (memory.credibility > 0.65f) {
                MindFlowAmber
            } else {
                MindFlowTextTertiary
            },
            trackColor = MindFlowLine,
        )
        Spacer(Modifier.height(5.dp))
        Row {
            Text(
                "${memory.source} · ${timeAgo(memory.createdAt)} · 可信度 ${(memory.credibility * 100).toInt()}%",
                style = MaterialTheme.typography.labelSmall,
                color = MindFlowTextTertiary,
            )
            Spacer(Modifier.weight(1f))
            Text(
                memory.related.joinToString(" · "),
                style = MaterialTheme.typography.labelSmall,
                color = MindFlowCyan.copy(alpha = 0.75f),
            )
        }
    }
}
