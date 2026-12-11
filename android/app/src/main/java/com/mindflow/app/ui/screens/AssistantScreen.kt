package com.mindflow.app.ui.screens

import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.AutoAwesome
import androidx.compose.material.icons.outlined.ChevronRight
import androidx.compose.material.icons.outlined.Send
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.listSaver
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.snapshots.SnapshotStateList
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.mindflow.app.R
import com.mindflow.app.data.model.EventStatus
import com.mindflow.app.data.model.MemoryStatus
import com.mindflow.app.data.model.TaskStatus
import com.mindflow.app.ui.MindFlowViewModel
import com.mindflow.app.ui.components.Chip
import com.mindflow.app.ui.components.SourceChip
import com.mindflow.app.ui.components.StatusChip
import com.mindflow.app.ui.theme.MindFlowBg
import com.mindflow.app.ui.theme.MindFlowGreen
import com.mindflow.app.ui.theme.MindFlowInk
import com.mindflow.app.ui.theme.MindFlowLine
import com.mindflow.app.ui.theme.MindFlowLineSoft
import com.mindflow.app.ui.theme.MindFlowMint
import com.mindflow.app.ui.theme.MindFlowSurface
import com.mindflow.app.ui.theme.MindFlowSurfaceHigh
import com.mindflow.app.ui.theme.MindFlowText
import com.mindflow.app.ui.theme.MindFlowTextSecondary
import com.mindflow.app.ui.theme.MindFlowTextTertiary
import com.mindflow.app.util.timeAgo

private data class ChatMessage(val fromUser: Boolean, val text: String)

@Composable
fun AssistantScreen(
    viewModel: MindFlowViewModel,
    onOpenTask: (String) -> Unit,
    onNavigate: (String) -> Unit,
) {
    val tasks by viewModel.tasks.collectAsStateWithLifecycle()
    val events by viewModel.events.collectAsStateWithLifecycle()
    val memories by viewModel.memories.collectAsStateWithLifecycle()
    val listState = rememberLazyListState()

    val pendingTasks = tasks.filter {
        it.status == TaskStatus.WAITING_CONFIRMATION ||
            it.status == TaskStatus.WAITING_REVIEW ||
            it.status == TaskStatus.RUNNING
    }
    val unread = events.count { it.status == EventStatus.PENDING }
    val taskPart = if (pendingTasks.isEmpty()) {
        "今天暂时没有待决定的事"
    } else {
        "今天有 ${pendingTasks.size} 件事等你决定：${pendingTasks.take(2).joinToString("、") { it.title }}"
    }
    val dailyBrief = "你好，林深。$taskPart。还有 $unread 条重要消息。你想先看任务还是消息？"

    val chat = rememberSaveable(
        saver = listSaver<SnapshotStateList<ChatMessage>, String>(
            save = { list -> list.map { (if (it.fromUser) "u:" else "a:") + it.text } },
            restore = { saved ->
                mutableStateListOf(
                    *saved.map { entry ->
                        ChatMessage(
                            fromUser = entry.startsWith("u:"),
                            text = entry.substring(2),
                        )
                    }.toTypedArray(),
                )
            },
        ),
    ) { mutableStateListOf(ChatMessage(fromUser = false, text = dailyBrief)) }
    LaunchedEffect(pendingTasks.size, events.size) {
        if (chat.size == 1) {
            chat[0] = ChatMessage(fromUser = false, text = dailyBrief)
        }
    }
    var input by remember { mutableStateOf("") }

    fun answer(question: String): String = when {
        question.contains("总结") || question.contains("消息") -> {
            val important = events.take(3).joinToString("；") { it.title }
            "今天共 ${events.size} 条消息，${events.count { it.status.name == "PENDING" }} 条待处理。重点：$important。需要我把它们合并成一份摘要吗？"
        }
        question.contains("任务") -> {
            val open = tasks.filter { it.status !in DONE_STATUSES }
            val titles = open.take(3).joinToString("；") { "${it.id} ${it.title}" }
            "当前有 ${open.size} 个未完成任务：$titles。其中 ${open.count { it.risk.name == "HIGH" }} 个为高风险，建议优先处理。"
        }
        question.contains("退款") || question.contains("MF-2041") -> {
            val task = tasks.firstOrNull { it.id == "MF-2041" }
            if (task == null) {
                "没有找到 MF-2041，可能已被归档。"
            } else {
                "MF-2041「${task.title}」当前状态：${task.status.label}，影响 ${task.impacts.size} 项，其中 ${task.impacts.count { it.relation.name == "CONFIRMED" }} 项有直接证据。下一步建议先确认 M-007 的运费口径，再审核代码差异。"
            }
        }
        question.contains("记忆") || question.contains("项目") -> {
            val conflict = memories.firstOrNull { it.status == MemoryStatus.CONFLICT }
            "当前有 ${memories.size} 条记忆，其中 ${memories.count { it.status == MemoryStatus.ACTIVE }} 条有效。${conflict?.let { "注意：${it.id} 与其他记忆存在冲突，建议先确认。" } ?: "记忆状态正常。"}"
        }
        else -> "我在当前项目上下文里找到了 ${memories.size} 条记忆和相关任务。你可以问我「总结今天的消息」「提取任务」或「继续处理退款」。"
    }

    fun send(text: String) {
        val trimmed = text.trim()
        if (trimmed.isEmpty()) return
        chat.add(ChatMessage(fromUser = true, text = trimmed))
        chat.add(ChatMessage(fromUser = false, text = answer(trimmed)))
        input = ""
    }

    LaunchedEffect(chat.size) {
        if (chat.isNotEmpty()) {
            listState.animateScrollToItem(chat.lastIndex)
        }
    }

    Column(
        modifier = Modifier
            .fillMaxWidth()
            .imePadding()
            .navigationBarsPadding(),
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 18.dp, vertical = 14.dp),
        ) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Box(
                    Modifier
                        .size(42.dp)
                        .background(Color.White, CircleShape),
                    contentAlignment = Alignment.Center,
                ) {
                    Image(
                        painter = painterResource(R.drawable.flow_core),
                        contentDescription = "流核",
                        modifier = Modifier
                            .size(38.dp)
                            .clip(CircleShape),
                        contentScale = ContentScale.Crop,
                    )
                }
                Spacer(Modifier.width(10.dp))
                Column(Modifier.weight(1f)) {
                    Text("MindFlow AI", style = MaterialTheme.typography.titleLarge, color = MindFlowText)
                    Text(
                        "基于你的项目记忆回答",
                        style = MaterialTheme.typography.labelSmall,
                        color = MindFlowTextTertiary,
                    )
                }
                Chip("在线", MindFlowGreen)
            }
            Spacer(Modifier.height(12.dp))
            Row(
                horizontalArrangement = Arrangement.spacedBy(6.dp),
            ) {
                Chip("Aurora 项目", MindFlowMint)
                Chip("${memories.count { it.status == MemoryStatus.ACTIVE }} 条记忆", MindFlowTextSecondary)
                Chip("${tasks.count { it.status !in DONE_STATUSES }} 个任务", MindFlowTextSecondary)
            }
        }

        LazyColumn(
            state = listState,
            modifier = Modifier
                .weight(1f)
                .fillMaxWidth(),
            contentPadding = PaddingValues(horizontal = 18.dp, vertical = 4.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            items(chat) { message ->
                ChatBubble(message)
            }


            item {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(top = 4.dp),
                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                ) {
                    PromptChip("总结今天的消息") { send("总结今天的消息") }
                    PromptChip("提取任务") { send("提取今天的任务") }
                }
            }
            item {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                ) {
                    PromptChip("继续处理退款") { send("继续处理退款问题") }
                    PromptChip("查看项目记忆") { send("查看项目记忆") }
                }
            }
            item { Spacer(Modifier.height(8.dp)) }
        }

        Row(
            modifier = Modifier
                .fillMaxWidth()
                .background(MindFlowBg)
                .padding(horizontal = 14.dp, vertical = 10.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            OutlinedTextField(
                value = input,
                onValueChange = { input = it },
                modifier = Modifier.weight(1f),
                placeholder = { Text("问 MindFlow…", color = MindFlowTextTertiary, fontSize = 12.sp) },
                singleLine = true,
                shape = RoundedCornerShape(18.dp),
                colors = OutlinedTextFieldDefaults.colors(
                    focusedBorderColor = MindFlowMint,
                    unfocusedBorderColor = MindFlowLineSoft,
                    focusedContainerColor = MindFlowSurface,
                    unfocusedContainerColor = MindFlowSurface,
                    cursorColor = MindFlowMint,
                ),
            )
            Spacer(Modifier.width(8.dp))
            IconButton(
                onClick = { send(input) },
                modifier = Modifier
                    .size(46.dp)
                    .background(MindFlowMint, CircleShape),
            ) {
                Icon(
                    Icons.Outlined.Send,
                    contentDescription = "发送",
                    tint = MindFlowInk,
                    modifier = Modifier.size(19.dp),
                )
            }
        }
    }
}

@Composable
private fun ChatBubble(message: ChatMessage) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = if (message.fromUser) Arrangement.End else Arrangement.Start,
    ) {
        if (!message.fromUser) {
            Box(
                Modifier
                    .padding(top = 2.dp)
                    .size(26.dp)
                    .background(Color.White, CircleShape),
                contentAlignment = Alignment.Center,
            ) {
                Image(
                    painter = painterResource(R.drawable.flow_core),
                    contentDescription = "流核",
                    modifier = Modifier
                        .size(24.dp)
                        .clip(CircleShape),
                    contentScale = ContentScale.Crop,
                )
            }
            Spacer(Modifier.width(8.dp))
        }
        Box(
            modifier = Modifier
                .background(
                    if (message.fromUser) MindFlowMint else MindFlowSurface,
                    RoundedCornerShape(
                        topStart = 18.dp,
                        topEnd = 18.dp,
                        bottomStart = if (message.fromUser) 18.dp else 5.dp,
                        bottomEnd = if (message.fromUser) 5.dp else 18.dp,
                    ),
                )
                .padding(horizontal = 14.dp, vertical = 11.dp),
        ) {
            Text(
                message.text,
                style = MaterialTheme.typography.bodyMedium,
                color = if (message.fromUser) MindFlowInk else MindFlowTextSecondary,
            )
        }
    }
}

@Composable
private fun PromptChip(label: String, onClick: () -> Unit) {
    Box(
        modifier = Modifier
            .background(MindFlowSurface, RoundedCornerShape(999.dp))
            .clickable(onClick = onClick)
            .padding(horizontal = 11.dp, vertical = 7.dp),
    ) {
        Text(
            label,
            color = MindFlowTextSecondary,
            fontSize = 11.sp,
            modifier = Modifier
                .padding(1.dp),
        )
    }
}
