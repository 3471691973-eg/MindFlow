package com.mindflow.app.ui.components

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.CheckCircle
import androidx.compose.material.icons.outlined.ErrorOutline
import androidx.compose.material.icons.outlined.Info
import androidx.compose.material.icons.outlined.Lock
import androidx.compose.material3.Card
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.mindflow.app.data.model.*
import com.mindflow.app.ui.theme.*
import com.mindflow.app.util.formatClock
import com.mindflow.app.util.percent
import com.mindflow.app.util.timeAgo

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun MindFlowCard(
    modifier: Modifier = Modifier,
    onClick: (() -> Unit)? = null,
    content: @Composable ColumnScope.() -> Unit,
) {
    val colors = CardDefaults.cardColors(containerColor = Color.Transparent)
    val border = BorderStroke(
        1.dp,
        Brush.linearGradient(
            listOf(
                Color.White.copy(alpha = 0.85f),
                MindFlowMint.copy(alpha = 0.55f),
                Color.White.copy(alpha = 0.18f),
            ),
        ),
    )
    val shape = RoundedCornerShape(22.dp)
    val glassBackground = Brush.linearGradient(
        listOf(
            Color(0xFF16181A).copy(alpha = 0.78f),
            Color(0xFF0B0C0D).copy(alpha = 0.72f),
        ),
    )
    val glassSheen = Brush.verticalGradient(
        listOf(MindFlowMint.copy(alpha = 0.10f), Color.Transparent),
    )
    if (onClick != null) {
        Card(
            onClick = onClick,
            modifier = modifier.fillMaxWidth(),
            shape = shape,
            colors = colors,
            border = border,
        ) {
            Column(
                Modifier
                    .background(glassBackground)
                    .background(glassSheen)
                    .drawBehind {
                        drawRect(
                            Brush.radialGradient(
                                colors = listOf(MindFlowMint.copy(alpha = 0.16f), Color.Transparent),
                                center = Offset(size.width * 0.15f, 0f),
                                radius = size.width * 0.90f,
                            ),
                        )
                        drawRoundRect(
                            brush = Brush.verticalGradient(
                                listOf(MindFlowMint.copy(alpha = 0.26f), Color.Transparent),
                            ),
                            topLeft = Offset(3.dp.toPx(), 3.dp.toPx()),
                            size = androidx.compose.ui.geometry.Size(
                                size.width - 6.dp.toPx(),
                                size.height - 6.dp.toPx(),
                            ),
                            cornerRadius = androidx.compose.ui.geometry.CornerRadius(19.dp.toPx()),
                            style = androidx.compose.ui.graphics.drawscope.Stroke(width = 1.dp.toPx()),
                        )
                        drawRoundRect(
                            brush = Brush.linearGradient(
                                colors = listOf(Color.Transparent, Color.Black.copy(alpha = 0.35f)),
                                start = Offset.Zero,
                                end = Offset(size.width, size.height),
                            ),
                            topLeft = Offset(2.dp.toPx(), 2.dp.toPx()),
                            size = androidx.compose.ui.geometry.Size(
                                size.width - 4.dp.toPx(),
                                size.height - 4.dp.toPx(),
                            ),
                            cornerRadius = androidx.compose.ui.geometry.CornerRadius(20.dp.toPx()),
                            style = androidx.compose.ui.graphics.drawscope.Stroke(width = 2.5.dp.toPx()),
                        )
                    }
                    .padding(18.dp),
                content = content,
            )
        }
    } else {
        Card(
            modifier = modifier.fillMaxWidth(),
            shape = shape,
            colors = colors,
            border = border,
        ) {
            Column(
                Modifier
                    .background(glassBackground)
                    .background(glassSheen)
                    .drawBehind {
                        drawRect(
                            Brush.radialGradient(
                                colors = listOf(MindFlowMint.copy(alpha = 0.16f), Color.Transparent),
                                center = Offset(size.width * 0.15f, 0f),
                                radius = size.width * 0.90f,
                            ),
                        )
                        drawRoundRect(
                            brush = Brush.verticalGradient(
                                listOf(MindFlowMint.copy(alpha = 0.26f), Color.Transparent),
                            ),
                            topLeft = Offset(3.dp.toPx(), 3.dp.toPx()),
                            size = androidx.compose.ui.geometry.Size(
                                size.width - 6.dp.toPx(),
                                size.height - 6.dp.toPx(),
                            ),
                            cornerRadius = androidx.compose.ui.geometry.CornerRadius(19.dp.toPx()),
                            style = androidx.compose.ui.graphics.drawscope.Stroke(width = 1.dp.toPx()),
                        )
                        drawRoundRect(
                            brush = Brush.linearGradient(
                                colors = listOf(Color.Transparent, Color.Black.copy(alpha = 0.35f)),
                                start = Offset.Zero,
                                end = Offset(size.width, size.height),
                            ),
                            topLeft = Offset(2.dp.toPx(), 2.dp.toPx()),
                            size = androidx.compose.ui.geometry.Size(
                                size.width - 4.dp.toPx(),
                                size.height - 4.dp.toPx(),
                            ),
                            cornerRadius = androidx.compose.ui.geometry.CornerRadius(20.dp.toPx()),
                            style = androidx.compose.ui.graphics.drawscope.Stroke(width = 2.5.dp.toPx()),
                        )
                    }
                    .padding(18.dp),
                content = content,
            )
        }
    }
}

@Composable
fun glassTextFieldColors() = OutlinedTextFieldDefaults.colors(
    focusedBorderColor = MindFlowMint,
    unfocusedBorderColor = MindFlowMint.copy(alpha = 0.40f),
    focusedContainerColor = MindFlowSurface.copy(alpha = 0.75f),
    unfocusedContainerColor = MindFlowSurface.copy(alpha = 0.55f),
    cursorColor = MindFlowMint,
    focusedTextColor = MindFlowText,
    unfocusedTextColor = MindFlowText,
    focusedPlaceholderColor = MindFlowTextTertiary,
    unfocusedPlaceholderColor = MindFlowTextTertiary,
)

@Composable
fun Chip(
    text: String,
    color: Color,
    modifier: Modifier = Modifier,
) {
    Box(
        modifier = modifier
            .background(color.copy(alpha = 0.12f), RoundedCornerShape(999.dp))
            .border(1.dp, color.copy(alpha = 0.26f), RoundedCornerShape(999.dp))
            .padding(horizontal = 8.dp, vertical = 3.dp),
    ) {
        Text(
            text = text,
            color = color,
            style = MaterialTheme.typography.labelSmall,
            fontWeight = FontWeight.Medium,
        )
    }
}

@Composable
fun StatusChip(status: TaskStatus) {
    Chip(status.label, statusColor(status))
}

@Composable
fun PriorityChip(priority: Priority) {
    Chip(priority.label, priorityColor(priority))
}

@Composable
fun RiskChip(risk: RiskLevel) {
    Chip(risk.label, riskColor(risk))
}

@Composable
fun SourceChip(source: SourceType) {
    Chip(source.label, sourceColor(source))
}

@Composable
fun SectionTitle(
    title: String,
    subtitle: String? = null,
    trailing: (@Composable () -> Unit)? = null,
) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        verticalAlignment = Alignment.Top,
    ) {
        Column(Modifier.weight(1f)) {
            Text(
                text = title,
                style = MaterialTheme.typography.titleLarge,
                color = MindFlowText,
            )
            if (subtitle != null) {
                Spacer(Modifier.height(4.dp))
                Text(
                    text = subtitle,
                    style = MaterialTheme.typography.bodySmall,
                    color = MindFlowTextTertiary,
                )
            }
        }
        if (trailing != null) trailing()
    }
}

@Composable
fun StatTile(
    label: String,
    value: String,
    hint: String,
    tint: Color,
    modifier: Modifier = Modifier,
) {
    Card(
        modifier = modifier,
        shape = RoundedCornerShape(20.dp),
        colors = CardDefaults.cardColors(containerColor = MindFlowSurface),
        border = BorderStroke(1.dp, MindFlowLine),
    ) {
        Column(Modifier.padding(14.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Box(
                    Modifier
                        .size(7.dp)
                        .background(tint, RoundedCornerShape(999.dp)),
                )
                Spacer(Modifier.width(6.dp))
                Text(label, style = MaterialTheme.typography.bodySmall, color = MindFlowTextSecondary)
            }
            Spacer(Modifier.height(6.dp))
            Text(
                value,
                style = MaterialTheme.typography.headlineMedium,
                color = MindFlowText,
                fontWeight = FontWeight.SemiBold,
            )
            Spacer(Modifier.height(2.dp))
            Text(hint, style = MaterialTheme.typography.labelSmall, color = MindFlowTextTertiary)
        }
    }
}

@Composable
fun TaskListItem(
    task: Task,
    onClick: () -> Unit,
) {
    MindFlowCard(onClick = onClick) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            SourceChip(task.source)
            Spacer(Modifier.width(5.dp))
            PriorityChip(task.priority)
            Spacer(Modifier.width(5.dp))
            RiskChip(task.risk)
            Spacer(Modifier.weight(1f))
            Text(task.id, style = MaterialTheme.typography.labelSmall, color = MindFlowTextTertiary)
        }
        Spacer(Modifier.height(9.dp))
        Text(
            task.title,
            style = MaterialTheme.typography.titleMedium,
            color = MindFlowText,
            maxLines = 2,
            overflow = TextOverflow.Ellipsis,
        )
        Spacer(Modifier.height(4.dp))
        Text(
            task.summary,
            style = MaterialTheme.typography.bodySmall,
            color = MindFlowTextTertiary,
            maxLines = 2,
            overflow = TextOverflow.Ellipsis,
        )
        if (task.status == TaskStatus.RUNNING && task.execution != null) {
            Spacer(Modifier.height(10.dp))
            LinearProgressIndicator(
                progress = { task.execution.progress / 100f },
                modifier = Modifier
                    .fillMaxWidth()
                    .height(4.dp),
                color = MindFlowCyan,
                trackColor = MindFlowLine,
            )
        }
        Spacer(Modifier.height(10.dp))
        HorizontalDivider(color = MindFlowLine.copy(alpha = 0.7f))
        Spacer(Modifier.height(8.dp))
        Row(verticalAlignment = Alignment.CenterVertically) {
            StatusChip(task.status)
            Spacer(Modifier.weight(1f))
            Text(
                "${task.project} · ${timeAgo(task.updatedAt)}",
                style = MaterialTheme.typography.labelSmall,
                color = MindFlowTextTertiary,
            )
        }
    }
}

@Composable
fun ImpactItemCard(item: ImpactItem) {
    MindFlowCard {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Chip(item.type.label, impactColor(item.type))
            Spacer(Modifier.width(6.dp))
            Chip(
                item.relation.label,
                when (item.relation) {
                    ImpactRelation.CONFIRMED -> MindFlowGreen
                    ImpactRelation.SUSPECTED -> MindFlowAmber
                    ImpactRelation.PENDING -> MindFlowTextTertiary
                },
            )
            Spacer(Modifier.weight(1f))
            Text(percent(item.confidence), color = MindFlowTextTertiary, fontSize = 11.sp)
        }
        Spacer(Modifier.height(8.dp))
        Text(item.name, style = MaterialTheme.typography.titleMedium, color = MindFlowText)
        if (item.path != null) {
            Text(
                item.path,
                style = MaterialTheme.typography.bodySmall,
                color = MindFlowCyan.copy(alpha = 0.8f),
                fontFamily = FontFamily.Monospace,
            )
        }
        Spacer(Modifier.height(8.dp))
        LinearProgressIndicator(
            progress = { item.confidence },
            modifier = Modifier
                .fillMaxWidth()
                .height(4.dp),
            color = when (item.relation) {
                ImpactRelation.CONFIRMED -> MindFlowGreen
                ImpactRelation.SUSPECTED -> MindFlowAmber
                ImpactRelation.PENDING -> MindFlowTextTertiary
            },
            trackColor = MindFlowLine,
        )
        Spacer(Modifier.height(8.dp))
        Text(
            "证据：${item.evidence}",
            style = MaterialTheme.typography.bodySmall,
            color = MindFlowTextSecondary,
        )
    }
}

@Composable
fun PermissionRow(permission: PermissionItem) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(vertical = 7.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Icon(
            imageVector = if (permission.granted) Icons.Outlined.CheckCircle else Icons.Outlined.Lock,
            contentDescription = null,
            tint = if (permission.granted) MindFlowGreen else MindFlowTextTertiary,
            modifier = Modifier.size(16.dp),
        )
        Spacer(Modifier.width(8.dp))
        Column(Modifier.weight(1f)) {
            Text(permission.label, style = MaterialTheme.typography.bodyMedium, color = MindFlowText)
            Text(
                permission.detail,
                style = MaterialTheme.typography.labelSmall,
                color = MindFlowTextTertiary,
            )
        }
        RiskChip(permission.risk)
    }
}

@Composable
fun LogPane(
    logs: List<ExecutionLog>,
    modifier: Modifier = Modifier,
    live: Boolean = false,
) {
    val scroll = rememberScrollState()
    LaunchedEffect(logs.size) {
        scroll.animateScrollTo(scroll.maxValue)
    }
    Column(
        modifier = modifier
            .fillMaxWidth()
            .heightIn(max = 280.dp)
            .background(Color(0xFF121212), RoundedCornerShape(12.dp))
            .padding(10.dp)
            .verticalScroll(scroll),
    ) {
        Text(
            text = if (live) "● LIVE · worker-win-01" else "worker-win-01 · 执行日志",
            color = if (live) MindFlowGreen else MindFlowTextTertiary,
            fontSize = 10.sp,
            fontFamily = FontFamily.Monospace,
        )
        Spacer(Modifier.height(8.dp))
        if (logs.isEmpty()) {
            Text(
                "等待执行输出…",
                color = MindFlowTextTertiary,
                fontSize = 11.sp,
                fontFamily = FontFamily.Monospace,
            )
        }
        logs.takeLast(40).forEach { line ->
            Row(Modifier.padding(vertical = 1.dp)) {
                Text(
                    formatClock(line.time),
                    color = Color(0xFF34445B),
                    fontSize = 9.sp,
                    fontFamily = FontFamily.Monospace,
                    modifier = Modifier.width(52.dp),
                )
                Text(
                    text = line.text,
                    color = when (line.level) {
                        "success" -> Color(0xFF6EE7B7)
                        "warn" -> Color(0xFFFCD34D)
                        "error" -> Color(0xFFFDA4AF)
                        "cmd" -> Color(0xFF93C5FD)
                        else -> Color(0xFF9DB0C8)
                    },
                    fontSize = 10.sp,
                    fontFamily = FontFamily.Monospace,
                )
            }
        }
    }
}

@Composable
fun EmptyHint(text: String, modifier: Modifier = Modifier) {
    Box(
        modifier = modifier
            .fillMaxWidth()
            .padding(vertical = 26.dp),
        contentAlignment = Alignment.Center,
    ) {
        Text(text, color = MindFlowTextTertiary, style = MaterialTheme.typography.bodySmall)
    }
}

@Composable
fun RowChips(vararg labels: String) {
    Row(horizontalArrangement = Arrangement.spacedBy(5.dp)) {
        labels.forEach { label ->
            Chip(label, MindFlowTextSecondary)
        }
    }
}

@Composable
fun TestResultRow(test: TestResult) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(vertical = 6.dp),
        verticalAlignment = Alignment.Top,
    ) {
        Icon(
            imageVector = when (test.status) {
                "passed" -> Icons.Outlined.CheckCircle
                "failed" -> Icons.Outlined.ErrorOutline
                else -> Icons.Outlined.Info
            },
            contentDescription = null,
            tint = when (test.status) {
                "passed" -> MindFlowGreen
                "failed" -> MindFlowRed
                else -> MindFlowTextTertiary
            },
            modifier = Modifier
                .padding(top = 2.dp)
                .size(15.dp),
        )
        Spacer(Modifier.width(8.dp))
        Column(Modifier.weight(1f)) {
            Text(
                test.name,
                color = MindFlowTextSecondary,
                fontSize = 11.sp,
                fontFamily = FontFamily.Monospace,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
            Text(test.suite, color = MindFlowTextTertiary, fontSize = 9.sp)
            test.note?.let {
                Text(it, color = MindFlowAmber, fontSize = 9.sp)
            }
        }
        Text(
            if (test.status == "skipped") "skipped" else "%.2fs".format(test.duration),
            color = MindFlowTextTertiary,
            fontSize = 9.sp,
        )
    }
}

// ---------------------------------------------------------------
// 颜色映射
// ---------------------------------------------------------------

fun statusColor(status: TaskStatus): Color = when (status) {
    TaskStatus.RECEIVED,
    TaskStatus.CANCELLED,
    TaskStatus.ARCHIVED -> MindFlowTextTertiary

    TaskStatus.UNDERSTANDING,
    TaskStatus.VERIFYING -> MindFlowViolet

    TaskStatus.WAITING_CONFIRMATION,
    TaskStatus.WAITING_REVIEW -> MindFlowAmber

    TaskStatus.READY,
    TaskStatus.RUNNING -> MindFlowCyan

    TaskStatus.DELIVERED -> MindFlowGreen
    TaskStatus.FAILED -> MindFlowRed
}

fun priorityColor(priority: Priority): Color = when (priority) {
    Priority.P0 -> MindFlowAccent
    Priority.P1 -> MindFlowTextSecondary
    Priority.P2 -> MindFlowTextTertiary
}

fun riskColor(risk: RiskLevel): Color = when (risk) {
    RiskLevel.LOW -> MindFlowMint
    RiskLevel.MEDIUM -> MindFlowTextSecondary
    RiskLevel.HIGH -> MindFlowAccent
}

fun sourceColor(source: SourceType): Color = when (source) {
    SourceType.ANDROID -> MindFlowCyan
    SourceType.DINGTALK -> MindFlowWarmGrey
    SourceType.FEISHU -> MindFlowMint
    SourceType.GITHUB -> MindFlowTextSecondary
    SourceType.USER -> MindFlowGreen
    SourceType.SYSTEM -> MindFlowTextTertiary
}

fun impactColor(type: ImpactType): Color = when (type) {
    ImpactType.TASK -> MindFlowCyan
    ImpactType.MODULE -> MindFlowViolet
    ImpactType.API -> MindFlowBlue
    ImpactType.TEST -> MindFlowGreen
    ImpactType.DECISION -> MindFlowAmber
    ImpactType.FILE -> MindFlowTextSecondary
}

fun memoryKindColor(kind: MemoryKind): Color = when (kind) {
    MemoryKind.DECISION -> MindFlowAmber
    MemoryKind.FACT -> MindFlowBlue
    MemoryKind.PREFERENCE -> MindFlowViolet
    MemoryKind.ISSUE -> MindFlowRed
    MemoryKind.SUMMARY -> MindFlowTextSecondary
}
