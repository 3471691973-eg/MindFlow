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
import androidx.compose.material.icons.outlined.Send
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.mindflow.app.R
import com.mindflow.app.data.model.ChatMessage
import com.mindflow.app.data.model.EventStatus
import com.mindflow.app.data.model.MemoryStatus
import com.mindflow.app.data.model.SessionState
import com.mindflow.app.data.model.TaskStatus
import com.mindflow.app.ui.MindFlowViewModel
import com.mindflow.app.ui.components.Chip
import com.mindflow.app.ui.theme.MindFlowBg
import com.mindflow.app.ui.theme.MindFlowGreen
import com.mindflow.app.ui.theme.MindFlowInk
import com.mindflow.app.ui.theme.MindFlowLineSoft
import com.mindflow.app.ui.theme.MindFlowMint
import com.mindflow.app.ui.theme.MindFlowRed
import com.mindflow.app.ui.theme.MindFlowSurface
import com.mindflow.app.ui.theme.MindFlowText
import com.mindflow.app.ui.theme.MindFlowTextSecondary
import com.mindflow.app.ui.theme.MindFlowTextTertiary

/**
 * AI 对话页。消息经后端 /api/v1/ai/conversations/{id}/messages/ 收发，
 * 客户端不直接调用模型，也不持有模型密钥。
 */
@Composable
fun AssistantScreen(
    viewModel: MindFlowViewModel,
    onOpenTask: (String) -> Unit,
    onNavigate: (String) -> Unit,
) {
    val tasks by viewModel.tasks.collectAsStateWithLifecycle()
    val events by viewModel.events.collectAsStateWithLifecycle()
    val memories by viewModel.memories.collectAsStateWithLifecycle()
    val chat by viewModel.chat.collectAsStateWithLifecycle()
    val chatBusy by viewModel.chatBusy.collectAsStateWithLifecycle()
    val chatError by viewModel.chatError.collectAsStateWithLifecycle()
    val session by viewModel.session.collectAsStateWithLifecycle()
    val listState = rememberLazyListState()

    val userName = (session as? SessionState.LoggedIn)?.user?.displayName.orEmpty()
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
    val dailyBrief = "你好，${userName.ifBlank { "你" }}。$taskPart。还有 $unread 条重要消息。你想先看任务还是消息？"

    val displayMessages = remember(chat, dailyBrief) {
        if (chat.isEmpty()) {
            listOf(ChatMessage(id = "greeting", fromUser = false, text = dailyBrief))
        } else {
            chat
        }
    }

    var input by remember { mutableStateOf("") }

    fun send(text: String) {
        val trimmed = text.trim()
        if (trimmed.isEmpty() || chatBusy) return
        viewModel.sendChat(trimmed)
        input = ""
    }

    LaunchedEffect(displayMessages.size, chatBusy) {
        if (displayMessages.isNotEmpty()) {
            listState.animateScrollToItem(displayMessages.lastIndex)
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
                        "由后端模型基于你的长期记忆回答",
                        style = MaterialTheme.typography.labelSmall,
                        color = MindFlowTextTertiary,
                    )
                }
                Chip(if (chatBusy) "思考中" else "在线", MindFlowGreen)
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
            items(displayMessages, key = { it.id }) { message ->
                ChatBubble(message)
            }

            if (chatBusy) {
                item { TypingBubble() }
            }

            chatError?.takeIf { it.isNotBlank() }?.let { error ->
                item {
                    Text(
                        error,
                        color = MindFlowRed,
                        fontSize = 11.sp,
                        modifier = Modifier
                            .fillMaxWidth()
                            .background(MindFlowRed.copy(alpha = 0.10f), RoundedCornerShape(10.dp))
                            .padding(horizontal = 12.dp, vertical = 9.dp),
                    )
                }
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
                    focusedTextColor = MindFlowText,
                    unfocusedTextColor = MindFlowText,
                ),
            )
            Spacer(Modifier.width(8.dp))
            IconButton(
                onClick = { send(input) },
                enabled = !chatBusy,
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
        Column(horizontalAlignment = if (message.fromUser) Alignment.End else Alignment.Start) {
            Box(
                modifier = Modifier
                    .background(
                        when {
                            message.failed -> MindFlowRed.copy(alpha = 0.14f)
                            message.fromUser -> MindFlowMint
                            else -> MindFlowSurface
                        },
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
                    color = when {
                        message.failed -> MindFlowRed
                        message.fromUser -> MindFlowInk
                        else -> MindFlowTextSecondary
                    },
                )
            }
            if (message.failed) {
                Text(
                    "发送失败",
                    color = MindFlowRed,
                    fontSize = 9.sp,
                    modifier = Modifier.padding(top = 3.dp, end = 4.dp),
                )
            }
        }
    }
}

@Composable
private fun TypingBubble() {
    Row(verticalAlignment = Alignment.CenterVertically) {
        Box(
            Modifier
                .size(26.dp)
                .background(Color.White, CircleShape),
            contentAlignment = Alignment.Center,
        ) {
            CircularProgressIndicator(
                modifier = Modifier.size(14.dp),
                strokeWidth = 1.6.dp,
                color = MindFlowInk,
            )
        }
        Spacer(Modifier.width(8.dp))
        Text("正在思考…", color = MindFlowTextTertiary, fontSize = 11.sp)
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
            modifier = Modifier.padding(1.dp),
        )
    }
}
