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
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.AutoAwesome
import androidx.compose.material.icons.outlined.CheckCircle
import androidx.compose.material.icons.outlined.Schedule
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.mindflow.app.data.model.EventStatus
import com.mindflow.app.data.model.TaskStatus
import com.mindflow.app.ui.MindFlowViewModel
import com.mindflow.app.ui.components.Chip
import com.mindflow.app.ui.components.MindFlowCard
import com.mindflow.app.ui.theme.MindFlowInk
import com.mindflow.app.ui.theme.MindFlowMint
import com.mindflow.app.ui.theme.MindFlowSurfaceHigh
import com.mindflow.app.ui.theme.MindFlowText
import com.mindflow.app.ui.theme.MindFlowTextSecondary
import com.mindflow.app.ui.theme.MindFlowTextTertiary
import com.mindflow.app.util.formatDateTime
import java.time.LocalDate
import java.time.format.DateTimeFormatter
import java.util.Locale

@Composable
fun DailyBriefScreen(
    viewModel: MindFlowViewModel,
    onOpenTask: (String) -> Unit,
) {
    val tasks by viewModel.tasks.collectAsStateWithLifecycle()
    val events by viewModel.events.collectAsStateWithLifecycle()

    val completed = tasks.filter { it.status == TaskStatus.DELIVERED }
    val pending = tasks.filter { it.status !in DONE_STATUSES }
    val important = events.filter { it.status == EventStatus.PENDING }.take(3)
    val dateLabel = LocalDate.now().format(
        DateTimeFormatter.ofPattern("M月d日 EEEE", Locale.SIMPLIFIED_CHINESE),
    )

    LazyColumn(
        contentPadding = PaddingValues(horizontal = 18.dp, vertical = 16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        item {
            Text("每日总结", style = MaterialTheme.typography.headlineLarge, color = MindFlowText)
            Spacer(Modifier.height(4.dp))
            Text(dateLabel, style = MaterialTheme.typography.bodySmall, color = MindFlowTextTertiary)
        }

        item {
            Box(
                modifier = Modifier
                    .fillMaxWidth()
                    .background(MindFlowMint, RoundedCornerShape(26.dp))
                    .padding(20.dp),
            ) {
                Column {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text(
                            "TODAY / BRIEF",
                            style = MaterialTheme.typography.labelSmall,
                            color = MindFlowInk.copy(alpha = 0.55f),
                        )
                        Spacer(Modifier.weight(1f))
                        Chip("已生成", MindFlowInk.copy(alpha = 0.75f))
                    }
                    Spacer(Modifier.height(16.dp))
                    Text(
                        "${pending.size}",
                        fontSize = 54.sp,
                        color = MindFlowInk,
                        lineHeight = 56.sp,
                    )
                    Text(
                        "件事还没处理",
                        style = MaterialTheme.typography.titleMedium,
                        color = MindFlowInk,
                    )
                    Spacer(Modifier.height(6.dp))
                    Text(
                        "今天完成 ${completed.size} 个任务，收到 ${events.size} 条消息。",
                        style = MaterialTheme.typography.bodySmall,
                        color = MindFlowInk.copy(alpha = 0.6f),
                    )
                    Spacer(Modifier.height(14.dp))
                    Button(
                        onClick = { pending.firstOrNull()?.let { onOpenTask(it.id) } },
                        colors = ButtonDefaults.buttonColors(
                            containerColor = MindFlowInk,
                            contentColor = MindFlowMint,
                        ),
                    ) { Text("继续处理", fontSize = 12.sp) }
                }
            }
        }

        item {
            MindFlowCard {
                SectionLine(Icons.Outlined.AutoAwesome, "AI 总结")
                Spacer(Modifier.height(8.dp))
                Text(
                    "今天重点围绕 Aurora 退款需求：${pending.take(2).joinToString("；") { it.title }}。建议先确认 M-007 的运费口径，再处理待审核结果；飞书课程项目的截止时间不要遗漏。",
                    style = MaterialTheme.typography.bodySmall,
                    color = MindFlowTextSecondary,
                )
            }
        }

        item {
            MindFlowCard {
                SectionLine(Icons.Outlined.Schedule, "未完成")
                Spacer(Modifier.height(8.dp))
                pending.take(3).forEachIndexed { index, task ->
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Column(Modifier.weight(1f)) {
                            Text(task.title, style = MaterialTheme.typography.bodyMedium, color = MindFlowText)
                            Text(
                                "${task.project} · ${formatDateTime(task.updatedAt)}",
                                style = MaterialTheme.typography.labelSmall,
                                color = MindFlowTextTertiary,
                            )
                        }
                        Text(task.status.label, color = MindFlowTextTertiary, fontSize = 10.sp)
                    }
                    if (index < pending.take(3).lastIndex) {
                        Spacer(Modifier.height(8.dp))
                        Box(Modifier.fillMaxWidth().height(1.dp).background(MindFlowSurfaceHigh))
                        Spacer(Modifier.height(8.dp))
                    }
                }
            }
        }

        item {
            MindFlowCard {
                SectionLine(Icons.Outlined.CheckCircle, "重要消息")
                Spacer(Modifier.height(8.dp))
                if (important.isEmpty()) {
                    Text("今天没有未处理的重要消息。", color = MindFlowTextTertiary, fontSize = 12.sp)
                }
                important.forEach { event ->
                    Row(Modifier.padding(vertical = 4.dp)) {
                        Box(
                            Modifier
                                .padding(top = 5.dp)
                                .size(6.dp)
                                .background(MindFlowMint, RoundedCornerShape(999.dp)),
                        )
                        Spacer(Modifier.width(8.dp))
                        Column {
                            Text(event.title, style = MaterialTheme.typography.bodyMedium, color = MindFlowText)
                            Text(event.app, style = MaterialTheme.typography.labelSmall, color = MindFlowTextTertiary)
                        }
                    }
                }
            }
        }

        item { Spacer(Modifier.height(8.dp)) }
    }
}

@Composable
private fun SectionLine(icon: androidx.compose.ui.graphics.vector.ImageVector, title: String) {
    Row(verticalAlignment = Alignment.CenterVertically) {
        Icon(icon, contentDescription = null, tint = MindFlowMint, modifier = Modifier.size(17.dp))
        Spacer(Modifier.width(7.dp))
        Text(title, style = MaterialTheme.typography.titleMedium, color = MindFlowText)
    }
}
