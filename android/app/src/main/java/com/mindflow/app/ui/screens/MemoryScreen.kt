package com.mindflow.app.ui.screens

import androidx.compose.foundation.background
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
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Add
import androidx.compose.material.icons.outlined.DeleteOutline
import androidx.compose.material.icons.outlined.WarningAmber
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.HorizontalDivider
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
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.mindflow.app.data.model.MemoryItem
import com.mindflow.app.data.model.MemoryKind
import com.mindflow.app.data.model.MemoryStatus
import com.mindflow.app.ui.MindFlowViewModel
import com.mindflow.app.ui.components.*
import com.mindflow.app.ui.theme.*
import com.mindflow.app.util.timeAgo

@Composable
fun MemoryScreen(viewModel: MindFlowViewModel) {
    val memories by viewModel.memories.collectAsStateWithLifecycle()
    var kindFilter by remember { mutableStateOf<MemoryKind?>(null) }
    var addOpen by remember { mutableStateOf(false) }
    var deleting by remember { mutableStateOf<MemoryItem?>(null) }
    var draft by remember { mutableStateOf("") }
    var draftKind by remember { mutableStateOf(MemoryKind.FACT) }

    val filtered = memories.filter { kindFilter == null || it.kind == kindFilter }
    val activeCount = memories.count { it.status == MemoryStatus.ACTIVE }
    val conflict = memories.firstOrNull { it.status == MemoryStatus.CONFLICT }

    LazyColumn(
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text("Memory Engine · Context Graph", style = MaterialTheme.typography.labelSmall, color = MindFlowCyan)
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
                "记忆不是聊天记录，而是可追溯的项目上下文；每条记忆保留来源、时间与可信度。",
                style = MaterialTheme.typography.bodyMedium,
                color = MindFlowTextSecondary,
            )
        }

        item {
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                StatTile("有效记忆", activeCount.toString(), "参与检索", MindFlowGreen, Modifier.weight(1f))
                StatTile("冲突", memories.count { it.status == MemoryStatus.CONFLICT }.toString(), "待确认", MindFlowAmber, Modifier.weight(1f))
                StatTile("已过期", memories.count { it.status == MemoryStatus.EXPIRED }.toString(), "待清理", MindFlowTextTertiary, Modifier.weight(1f))
            }
        }

        if (conflict != null) {
            item {
                MindFlowCard {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Icon(Icons.Outlined.WarningAmber, null, tint = MindFlowAmber, modifier = Modifier.size(18.dp))
                        Spacer(Modifier.width(7.dp))
                        Text("记忆冲突需要确认", style = MaterialTheme.typography.titleMedium, color = MindFlowAmber)
                    }
                    Spacer(Modifier.height(5.dp))
                    Text(
                        "${conflict.id} · ${conflict.content}",
                        style = MaterialTheme.typography.bodySmall,
                        color = MindFlowTextSecondary,
                    )
                    Spacer(Modifier.height(4.dp))
                    Text(
                        "建议结合最新需求 v2.4 确认口径后更新；冲突记忆不会直接参与自动决策。",
                        style = MaterialTheme.typography.labelSmall,
                        color = MindFlowTextTertiary,
                    )
                }
            }
        }

        item {
            MindFlowCard {
                SectionTitle("开发上下文图谱", "用户 · 项目 · 需求 · 任务 · 文件 · 测试 · 决策")
                Spacer(Modifier.height(10.dp))
                Box(
                    Modifier
                        .fillMaxWidth()
                        .background(MindFlowBg, RoundedCornerShape(10.dp))
                        .padding(12.dp),
                ) {
                    Text(
                        "用户\n  └─ 负责 → Aurora 支付平台\n" +
                            "       ├─ 需求 v2.4 → MF-2041 部分退款\n" +
                            "       ├─ 需求叠加规则 → MF-2042 优惠券\n" +
                            "       └─ 决策 DR-012 → 约束 2 个任务\n\n" +
                            "MF-2041 → refund/services.py → test_partial_refund\n" +
                            "MF-2042 → checkout/selectors.py → test_coupon_stack",
                        style = MaterialTheme.typography.labelSmall,
                        color = MindFlowTextSecondary,
                        fontFamily = FontFamily.Monospace,
                        lineHeight = 18.sp,
                    )
                }
                Spacer(Modifier.height(6.dp))
                Text(
                    "推测关系会明确标记为“待确认”，不会被当作确定依赖。",
                    style = MaterialTheme.typography.labelSmall,
                    color = MindFlowTextTertiary,
                )
            }
        }

        item {
            Row(
                modifier = Modifier.horizontalScroll(rememberScrollState()),
                horizontalArrangement = Arrangement.spacedBy(6.dp),
            ) {
                FilterChip(
                    selected = kindFilter == null,
                    onClick = { kindFilter = null },
                    label = { Text("全部") },
                    colors = FilterChipDefaults.filterChipColors(
                        selectedContainerColor = MindFlowCyan.copy(alpha = 0.16f),
                        selectedLabelColor = MindFlowCyan,
                        labelColor = MindFlowTextTertiary,
                        containerColor = MindFlowSurface,
                    ),
                )
                MemoryKind.entries.forEach { kind ->
                    FilterChip(
                        selected = kindFilter == kind,
                        onClick = { kindFilter = kind },
                        label = { Text(kind.label) },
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

        items(filtered, key = { it.id }) { memory ->
            MemoryCard(memory = memory, onDelete = { deleting = memory })
        }

        item { Spacer(Modifier.height(10.dp)) }
    }

    if (addOpen) {
        AlertDialog(
            onDismissRequest = { addOpen = false },
            title = { Text("添加项目记忆") },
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
                    Text("类型", style = MaterialTheme.typography.labelSmall, color = MindFlowTextTertiary)
                    Row(horizontalArrangement = Arrangement.spacedBy(5.dp)) {
                        listOf(MemoryKind.FACT, MemoryKind.DECISION, MemoryKind.PREFERENCE).forEach { kind ->
                            FilterChip(
                                selected = draftKind == kind,
                                onClick = { draftKind = kind },
                                label = { Text(kind.label, fontSize = 10.sp) },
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
                        "手动添加的记忆会参与后续任务检索，请确保来源明确。",
                        style = MaterialTheme.typography.labelSmall,
                        color = MindFlowTextTertiary,
                    )
                }
            },
            confirmButton = {
                Button(
                    onClick = {
                        if (draft.isNotBlank()) {
                            viewModel.addMemory(draft.trim(), draftKind)
                            addOpen = false
                        }
                    },
                    enabled = draft.isNotBlank(),
                    colors = ButtonDefaults.buttonColors(
                        containerColor = MindFlowCyan,
                        contentColor = MindFlowBg,
                    ),
                ) { Text("添加记忆") }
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
                    Text("删除后不会再参与任务检索，此操作无法撤销。", style = MaterialTheme.typography.labelSmall, color = MindFlowTextTertiary)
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
            Chip(memory.kind.label, memoryKindColor(memory.kind))
            Spacer(Modifier.width(5.dp))
            Chip(
                memory.status.label,
                when (memory.status) {
                    MemoryStatus.ACTIVE -> MindFlowGreen
                    MemoryStatus.CONFLICT -> MindFlowAmber
                    MemoryStatus.EXPIRED -> MindFlowTextTertiary
                },
            )
            Spacer(Modifier.weight(1f))
            Text(memory.id, style = MaterialTheme.typography.labelSmall, color = MindFlowTextTertiary)
            IconButton(onClick = onDelete, modifier = Modifier.size(28.dp)) {
                Icon(Icons.Outlined.DeleteOutline, contentDescription = "删除记忆", tint = MindFlowTextTertiary, modifier = Modifier.size(15.dp))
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
            color = if (memory.credibility > 0.85f) MindFlowGreen else if (memory.credibility > 0.65f) MindFlowAmber else MindFlowTextTertiary,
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
