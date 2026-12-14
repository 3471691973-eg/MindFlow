package com.mindflow.app.ui.screens

import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Assignment
import androidx.compose.material.icons.outlined.AutoAwesome
import androidx.compose.material.icons.outlined.ChevronRight
import androidx.compose.material.icons.outlined.Description
import androidx.compose.material.icons.outlined.Memory
import androidx.compose.material.icons.outlined.Send
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.listSaver
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.snapshots.SnapshotStateList
import androidx.compose.runtime.setValue
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlin.math.sin
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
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
import com.mindflow.app.ui.components.OrbAvatar
import com.mindflow.app.ui.components.AmbientBackground
import com.mindflow.app.ui.components.Chip
import com.mindflow.app.ui.components.SourceChip
import com.mindflow.app.ui.components.StatusChip
import com.mindflow.app.ui.theme.MindFlowMint
import com.mindflow.app.ui.theme.MindFlowText
import com.mindflow.app.ui.theme.MindFlowTextSecondary
import com.mindflow.app.ui.theme.MindFlowTextTertiary
import com.mindflow.app.util.timeAgo
import com.kyant.backdrop.Backdrop
import com.kyant.backdrop.backdrops.layerBackdrop
import com.kyant.backdrop.backdrops.rememberLayerBackdrop
import com.kyant.backdrop.drawBackdrop
import com.kyant.backdrop.effects.blur
import com.kyant.backdrop.effects.vibrancy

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

    val projects = remember(tasks, memories) {
        (tasks.map { it.project } + memories.map { it.project })
            .filter { it.isNotBlank() }
            .distinct()
            .sorted()
    }
    var selectedProject by rememberSaveable { mutableStateOf<String?>(null) }
    var projectMenuOpen by remember { mutableStateOf(false) }

    val scopedTasks = remember(tasks, selectedProject) {
        if (selectedProject == null) tasks else tasks.filter { it.project == selectedProject }
    }
    val scopedEvents = remember(events, selectedProject) {
        if (selectedProject == null) events else events.filter { it.project == selectedProject }
    }
    val scopedMemories = remember(memories, selectedProject) {
        if (selectedProject == null) memories else memories.filter { it.project == selectedProject }
    }

    val pendingTasks = scopedTasks.filter {
        it.status == TaskStatus.WAITING_CONFIRMATION ||
            it.status == TaskStatus.WAITING_REVIEW ||
            it.status == TaskStatus.RUNNING
    }
    val unread = scopedEvents.count { it.status == EventStatus.PENDING }
    val scopePrefix = selectedProject?.let { "在「$it」里，" } ?: ""
    val taskPart = if (pendingTasks.isEmpty()) {
        "今天暂时没有待决定的事"
    } else {
        "今天有 ${pendingTasks.size} 件事等你决定：${pendingTasks.take(2).joinToString("、") { it.title }}"
    }
    val dailyBrief = "你好，林深。$scopePrefix$taskPart。还有 $unread 条重要消息。你想先看任务还是消息？"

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
    LaunchedEffect(pendingTasks.size, scopedEvents.size, selectedProject) {
        if (chat.size == 1) {
            chat[0] = ChatMessage(fromUser = false, text = dailyBrief)
        }
    }
    var input by remember { mutableStateOf("") }
    var thinking by remember { mutableStateOf(false) }
    val scope = rememberCoroutineScope()

    fun answer(question: String): String = when {
        question.contains("总结") || question.contains("消息") -> {
            val important = scopedEvents.take(3).joinToString("；") { it.title }
            "今天共 ${scopedEvents.size} 条消息，${scopedEvents.count { it.status.name == "PENDING" }} 条待处理。重点：$important。需要我把它们合并成一份摘要吗？"
        }
        question.contains("任务") -> {
            val open = scopedTasks.filter { it.status !in DONE_STATUSES }
            val titles = open.take(3).joinToString("；") { "${it.id} ${it.title}" }
            "当前有 ${open.size} 个未完成任务：$titles。其中 ${open.count { it.risk.name == "HIGH" }} 个为高风险，建议优先处理。"
        }
        question.contains("退款") || question.contains("MF-2041") -> {
            val task = scopedTasks.firstOrNull { it.id == "MF-2041" }
            if (task == null) {
                "没有找到 MF-2041，可能已被归档。"
            } else {
                "MF-2041「${task.title}」当前状态：${task.status.label}，影响 ${task.impacts.size} 项，其中 ${task.impacts.count { it.relation.name == "CONFIRMED" }} 项有直接证据。下一步建议先确认 M-007 的运费口径，再审核代码差异。"
            }
        }
        question.contains("记忆") || question.contains("项目") -> {
            val conflict = scopedMemories.firstOrNull { it.status == MemoryStatus.CONFLICT }
            "当前有 ${scopedMemories.size} 条记忆，其中 ${scopedMemories.count { it.status == MemoryStatus.ACTIVE }} 条有效。${conflict?.let { "注意：${it.id} 与其他记忆存在冲突，建议先确认。" } ?: "记忆状态正常。"}"
        }
        else -> "我在${selectedProject?.let { "「$it」" } ?: "当前项目"}上下文里找到了 ${scopedMemories.size} 条记忆和相关任务。你可以问我「总结今天的消息」「提取任务」或「继续处理退款」。"
    }

    fun send(text: String) {
        val trimmed = text.trim()
        if (trimmed.isEmpty() || thinking) return
        chat.add(ChatMessage(fromUser = true, text = trimmed))
        input = ""
        thinking = true
        scope.launch {
            // 模拟思考延迟；接入真实接口后由请求状态驱动
            delay(2800)
            chat.add(ChatMessage(fromUser = false, text = answer(trimmed)))
            thinking = false
        }
    }

    LaunchedEffect(chat.size, thinking) {
        if (chat.isNotEmpty()) {
            listState.animateScrollToItem(if (thinking) chat.size else chat.lastIndex)
        }
    }

    val backdrop = rememberLayerBackdrop()

    Box(
        modifier = Modifier
            .fillMaxSize()
            .imePadding()
            .navigationBarsPadding(),
    ) {
        AmbientBackground(
            modifier = Modifier
                .fillMaxSize()
                .layerBackdrop(backdrop),
        )

        Column(modifier = Modifier.fillMaxSize()) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 18.dp)
                .padding(top = 6.dp, bottom = 8.dp),
        ) {
            Row(
                horizontalArrangement = Arrangement.spacedBy(6.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Box {
                    Chip(
                        text = (selectedProject ?: "全部项目") + " ▾",
                        color = MindFlowMint,
                        modifier = Modifier.clickable { projectMenuOpen = true },
                    )
                    DropdownMenu(
                        expanded = projectMenuOpen,
                        onDismissRequest = { projectMenuOpen = false },
                    ) {
                        DropdownMenuItem(
                            text = { Text("全部项目") },
                            onClick = {
                                selectedProject = null
                                projectMenuOpen = false
                            },
                        )
                        projects.forEach { name ->
                            DropdownMenuItem(
                                text = { Text(name) },
                                onClick = {
                                    selectedProject = name
                                    projectMenuOpen = false
                                },
                            )
                        }
                    }
                }
                Chip("${scopedMemories.count { it.status == MemoryStatus.ACTIVE }} 条记忆", MindFlowTextSecondary)
                Chip("${scopedTasks.count { it.status !in DONE_STATUSES }} 个任务", MindFlowTextSecondary)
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
            itemsIndexed(chat) { index, message ->
                ChatBubble(
                    message = message,
                    backdrop = backdrop,
                    avatarThinking = thinking && index == chat.lastIndex,
                )
            }

            if (thinking) {
                item { ThinkingBubble(backdrop) }
            }

            if (!thinking && chat.none { it.fromUser }) {
                item {
                    QuickActions(
                        backdrop = backdrop,
                        // 与 AI 气泡左缘对齐：头像 32dp + 间距 7dp
                        modifier = Modifier.padding(start = 49.dp, top = 6.dp),
                        onSend = { send(it) },
                    )
                }
            }
            item { Spacer(Modifier.height(8.dp)) }
        }

        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 14.dp, vertical = 10.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Box(
                modifier = Modifier
                    .weight(1f)
                    .drawBackdrop(
                        backdrop = backdrop,
                        shape = { RoundedCornerShape(20.dp) },
                        effects = {
                            vibrancy()
                            blur(10.dp.toPx())
                        },
                        onDrawSurface = { drawRect(Color.White.copy(alpha = 0.32f)) },
                    )
                    .border(1.dp, Color.White.copy(alpha = 0.65f), RoundedCornerShape(20.dp)),
            ) {
                OutlinedTextField(
                    value = input,
                    onValueChange = { input = it },
                    modifier = Modifier.fillMaxWidth(),
                    placeholder = { Text("问 MindFlow…", color = MindFlowTextTertiary, fontSize = 12.sp) },
                    singleLine = true,
                    shape = RoundedCornerShape(20.dp),
                    colors = OutlinedTextFieldDefaults.colors(
                        focusedContainerColor = Color.Transparent,
                        unfocusedContainerColor = Color.Transparent,
                        focusedBorderColor = Color.Transparent,
                        unfocusedBorderColor = Color.Transparent,
                        cursorColor = MindFlowMint,
                        focusedTextColor = MindFlowText,
                        unfocusedTextColor = MindFlowText,
                        focusedPlaceholderColor = MindFlowTextTertiary,
                        unfocusedPlaceholderColor = MindFlowTextTertiary,
                    ),
                )
            }
            Spacer(Modifier.width(8.dp))
            IconButton(
                onClick = { send(input) },
                modifier = Modifier
                    .size(46.dp)
                    .drawBackdrop(
                        backdrop = backdrop,
                        shape = { CircleShape },
                        effects = {
                            vibrancy()
                            blur(14.dp.toPx())
                        },
                        onDrawSurface = { drawRect(MindFlowMint.copy(alpha = 0.30f)) },
                    )
                    .border(1.dp, Color.White.copy(alpha = 0.70f), CircleShape),
            ) {
                Icon(
                    Icons.Outlined.Send,
                    contentDescription = "发送",
                    tint = MindFlowMint,
                    modifier = Modifier.size(19.dp),
                )
            }
        }
        }
    }
}

@Composable
private fun ChatBubble(
    message: ChatMessage,
    backdrop: Backdrop,
    avatarThinking: Boolean = false,
) {
    val bubbleShape = RoundedCornerShape(
        topStart = 18.dp,
        topEnd = 18.dp,
        bottomStart = if (message.fromUser) 18.dp else 5.dp,
        bottomEnd = if (message.fromUser) 5.dp else 18.dp,
    )
    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = if (message.fromUser) Arrangement.End else Arrangement.Start,
    ) {
        if (!message.fromUser) {
            Box(
                modifier = Modifier
                    .padding(top = 2.dp)
                    .size(42.dp),
                contentAlignment = Alignment.Center,
            ) {
                OrbAvatar(size = 35.dp, thinking = avatarThinking)
            }
            Spacer(Modifier.width(7.dp))
        }
        Box(
            modifier = Modifier
                .drawBackdrop(
                    backdrop = backdrop,
                    shape = { bubbleShape },
                    effects = {
                        vibrancy()
                        blur(10.dp.toPx())
                    },
                    onDrawSurface = {
                        drawRect(
                            if (message.fromUser) {
                                MindFlowMint.copy(alpha = 0.26f)
                            } else {
                                Color(0xFFE6F8F3).copy(alpha = 0.40f)
                            },
                        )
                    },
                )
                .border(1.dp, Color.White.copy(alpha = 0.65f), bubbleShape)
                .padding(horizontal = 14.dp, vertical = 11.dp),
        ) {
            Text(
                message.text,
                style = MaterialTheme.typography.bodyMedium,
                color = MindFlowText,
            )
        }
    }
}

@Composable
private fun ThinkingBubble(backdrop: Backdrop) {
    val transition = rememberInfiniteTransition(label = "thinking")
    val phase by transition.animateFloat(
        initialValue = 0f,
        targetValue = 1f,
        animationSpec = infiniteRepeatable(tween(1200, easing = LinearEasing)),
        label = "phase",
    )
    val bubbleShape = RoundedCornerShape(
        topStart = 18.dp,
        topEnd = 18.dp,
        bottomStart = 5.dp,
        bottomEnd = 18.dp,
    )
    Row(modifier = Modifier.fillMaxWidth(), verticalAlignment = Alignment.Top) {
        Box(
            modifier = Modifier
                .padding(top = 2.dp)
                .size(42.dp),
            contentAlignment = Alignment.Center,
        ) {
            OrbAvatar(size = 35.dp, thinking = true)
        }
        Spacer(Modifier.width(7.dp))
        Box(
            modifier = Modifier
                .drawBackdrop(
                    backdrop = backdrop,
                    shape = { bubbleShape },
                    effects = {
                        vibrancy()
                        blur(10.dp.toPx())
                    },
                    onDrawSurface = { drawRect(Color(0xFFE6F8F3).copy(alpha = 0.40f)) },
                )
                .border(1.dp, Color.White.copy(alpha = 0.65f), bubbleShape)
                .padding(horizontal = 16.dp, vertical = 14.dp),
        ) {
            Row(horizontalArrangement = Arrangement.spacedBy(5.dp)) {
                repeat(3) { i ->
                    val wave = sin(phase * 6.2831853 - i * 1.15)
                    val alpha = 0.25f + 0.55f * ((wave + 1.0) / 2.0).toFloat()
                    Box(
                        modifier = Modifier
                            .size(6.dp)
                            .background(MindFlowMint.copy(alpha = alpha), CircleShape),
                    )
                }
            }
        }
    }
}

private data class QuickAction(
    val title: String,
    val subtitle: String,
    val icon: ImageVector,
)

private val QUICK_ACTIONS = listOf(
    QuickAction("总结今天的消息", "把今天的消息合并成摘要", Icons.Outlined.Description),
    QuickAction("提取今天的任务", "从消息里找出待确认任务", Icons.Outlined.Assignment),
    QuickAction("查看项目记忆", "看看项目记住了什么", Icons.Outlined.Memory),
    QuickAction("继续处理退款", "回到 MF-2041 上下文", Icons.Outlined.ChevronRight),
)

@Composable
private fun QuickActions(
    backdrop: Backdrop,
    modifier: Modifier = Modifier,
    onSend: (String) -> Unit,
) {
    Column(
        modifier = modifier.fillMaxWidth(),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        QUICK_ACTIONS.chunked(2).forEach { rowActions ->
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                rowActions.forEach { action ->
                    QuickActionCard(
                        action = action,
                        backdrop = backdrop,
                        modifier = Modifier.weight(1f),
                        onClick = { onSend(action.title) },
                    )
                }
                if (rowActions.size == 1) Spacer(Modifier.weight(1f))
            }
        }
    }
}

@Composable
private fun QuickActionCard(
    action: QuickAction,
    backdrop: Backdrop,
    modifier: Modifier = Modifier,
    onClick: () -> Unit,
) {
    val shape = RoundedCornerShape(22.dp)
    Column(
        modifier = modifier
            .heightIn(min = 104.dp)
            .drawBackdrop(
                backdrop = backdrop,
                shape = { shape },
                effects = {
                    vibrancy()
                    blur(12.dp.toPx())
                },
                onDrawSurface = { drawRect(Color.White.copy(alpha = 0.30f)) },
            )
            .border(1.dp, Color.White.copy(alpha = 0.65f), shape)
            .clickable(onClick = onClick)
            .padding(horizontal = 13.dp, vertical = 12.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Box(
            modifier = Modifier
                .size(28.dp)
                .background(MindFlowMint.copy(alpha = 0.14f), CircleShape),
            contentAlignment = Alignment.Center,
        ) {
            Icon(
                action.icon,
                contentDescription = null,
                tint = MindFlowMint,
                modifier = Modifier.size(16.dp),
            )
        }
        Text(
            action.title,
            color = MindFlowText,
            fontSize = 12.sp,
            fontWeight = FontWeight.Medium,
        )
        Text(
            action.subtitle,
            color = MindFlowTextTertiary,
            fontSize = 9.sp,
            lineHeight = 12.sp,
        )
    }
}

