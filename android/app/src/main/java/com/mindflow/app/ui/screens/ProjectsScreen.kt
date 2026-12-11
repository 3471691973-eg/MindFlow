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
import androidx.compose.material.icons.outlined.ChevronRight
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.mindflow.app.data.mock.MockData
import com.mindflow.app.data.model.MemoryStatus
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

@Composable
fun ProjectsScreen(
    viewModel: MindFlowViewModel,
    onOpenTask: (String) -> Unit,
) {
    val tasks by viewModel.tasks.collectAsStateWithLifecycle()
    val memories by viewModel.memories.collectAsStateWithLifecycle()

    val auroraTasks = tasks.filter { it.project == "Aurora 支付平台" }
    val auroraMemories = memories.count { it.project == "Aurora 支付平台" }

    LazyColumn(
        contentPadding = PaddingValues(horizontal = 18.dp, vertical = 16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        item {
            Text("项目管理", style = MaterialTheme.typography.headlineLarge, color = MindFlowText)
            Spacer(Modifier.height(4.dp))
            Text(
                "把消息、任务和记忆归到具体项目",
                style = MaterialTheme.typography.bodySmall,
                color = MindFlowTextTertiary,
            )
        }

        item {
            ProjectCard(
                name = "Aurora 支付平台",
                repo = MockData.project.repo,
                stack = MockData.project.stack.take(3),
                taskCount = auroraTasks.size,
                memoryCount = auroraMemories,
                active = true,
            ) {
                auroraTasks.firstOrNull()?.let { onOpenTask(it.id) }
            }
        }

        item {
            ProjectCard(
                name = "Nebula 文档站",
                repo = "lin/nebula-docs",
                stack = listOf("React", "Vite", "MDX"),
                taskCount = tasks.count { it.project == "Nebula 文档站" },
                memoryCount = memories.count { it.project == "Nebula 文档站" },
                active = false,
            ) {}
        }

        item {
            MindFlowCard {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Box(
                        Modifier
                            .size(30.dp)
                            .background(MindFlowMint.copy(alpha = 0.12f), RoundedCornerShape(9.dp)),
                        contentAlignment = Alignment.Center,
                    ) {
                        Icon(
                            Icons.Outlined.AutoAwesome,
                            contentDescription = null,
                            tint = MindFlowMint,
                            modifier = Modifier.size(16.dp),
                        )
                    }
                    Spacer(Modifier.width(8.dp))
                    Text("AI 项目总结", style = MaterialTheme.typography.titleMedium, color = MindFlowText)
                }
                Spacer(Modifier.height(8.dp))
                Text(
                    "Aurora 当前处于退款需求变更阶段：MF-2041 正在执行，MF-2039 待审核。需要优先确认 M-007 的运费口径，避免影响金额校验。",
                    style = MaterialTheme.typography.bodySmall,
                    color = MindFlowTextSecondary,
                )
            }
        }

        item {
            Text("最近任务", style = MaterialTheme.typography.titleLarge, color = MindFlowText)
        }

        item {
            MindFlowCard {
                auroraTasks.take(3).forEachIndexed { index, task ->
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Column(Modifier.weight(1f)) {
                            Text(task.title, style = MaterialTheme.typography.bodyMedium, color = MindFlowText)
                            Text(
                                "${task.id} · ${task.status.label}",
                                style = MaterialTheme.typography.labelSmall,
                                color = MindFlowTextTertiary,
                            )
                        }
                        Icon(
                            Icons.Outlined.ChevronRight,
                            contentDescription = null,
                            tint = MindFlowTextTertiary,
                            modifier = Modifier.size(17.dp),
                        )
                    }
                    if (index < minOf(2, auroraTasks.lastIndex)) {
                        Spacer(Modifier.height(10.dp))
                        Box(Modifier.fillMaxWidth().height(1.dp).background(MindFlowSurfaceHigh))
                        Spacer(Modifier.height(10.dp))
                    }
                }
            }
        }

        item { Spacer(Modifier.height(8.dp)) }
    }
}

@Composable
private fun ProjectCard(
    name: String,
    repo: String,
    stack: List<String>,
    taskCount: Int,
    memoryCount: Int,
    active: Boolean,
    onClick: () -> Unit,
) {
    MindFlowCard(onClick = onClick) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Box(
                Modifier
                    .size(46.dp)
                    .background(if (active) MindFlowMint else MindFlowSurfaceHigh, RoundedCornerShape(14.dp)),
                contentAlignment = Alignment.Center,
            ) {
                Text(
                    name.take(1),
                    color = if (active) MindFlowInk else MindFlowTextSecondary,
                    fontSize = 20.sp,
                )
            }
            Spacer(Modifier.width(10.dp))
            Column(Modifier.weight(1f)) {
                Text(name, style = MaterialTheme.typography.titleMedium, color = MindFlowText)
                Text(
                    repo,
                    style = MaterialTheme.typography.labelSmall,
                    color = MindFlowTextTertiary,
                    fontFamily = FontFamily.Monospace,
                )
            }
            Chip(if (active) "进行中" else "暂停", if (active) MindFlowMint else MindFlowTextSecondary)
        }
        Spacer(Modifier.height(10.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            stack.forEach { Chip(it, MindFlowTextSecondary) }
        }
        Spacer(Modifier.height(10.dp))
        Row {
            Text("$taskCount 个任务 · $memoryCount 条记忆", color = MindFlowTextTertiary, fontSize = 10.sp)
            Spacer(Modifier.weight(1f))
            Text("最近更新", color = MindFlowTextTertiary, fontSize = 10.sp)
        }
    }
}
