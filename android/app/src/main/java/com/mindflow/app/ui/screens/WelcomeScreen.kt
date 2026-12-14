package com.mindflow.app.ui.screens

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.scaleIn
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.collectIsDraggedAsState
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.ArrowForward
import androidx.compose.material.icons.outlined.Apps
import androidx.compose.material.icons.outlined.AutoAwesome
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.mindflow.app.R
import com.mindflow.app.data.model.EventStatus
import com.mindflow.app.data.model.Task
import com.mindflow.app.data.model.TaskStatus
import com.mindflow.app.ui.MindFlowViewModel
import com.mindflow.app.ui.components.StatusChip
import com.mindflow.app.ui.components.statusColor
import com.mindflow.app.ui.theme.MindFlowBg
import com.mindflow.app.ui.theme.MindFlowInk
import com.mindflow.app.ui.theme.MindFlowMint
import com.mindflow.app.ui.theme.MindFlowSurface
import com.mindflow.app.ui.theme.MindFlowSurfaceHigh
import com.mindflow.app.ui.theme.MindFlowText
import com.mindflow.app.ui.theme.MindFlowTextSecondary
import com.mindflow.app.ui.theme.MindFlowTextTertiary
import com.mindflow.app.util.timeAgo
import kotlinx.coroutines.launch
import java.time.LocalDate
import java.time.format.DateTimeFormatter
import java.util.Locale

@Composable
fun WelcomeScreen(
    viewModel: MindFlowViewModel,
    userName: String = "林深",
    onEnter: () -> Unit,
) {
    val tasks by viewModel.tasks.collectAsStateWithLifecycle()
    val events by viewModel.events.collectAsStateWithLifecycle()
    val pagerState = rememberPagerState(pageCount = { 2 })
    val scope = rememberCoroutineScope()
    val entrance = remember { Animatable(0f) }
    val exit = remember { Animatable(1f) }
    var hasSeenBoth by remember { mutableStateOf(false) }
    var userDragged by remember { mutableStateOf(false) }
    val isDragged by pagerState.interactionSource.collectIsDraggedAsState()
    val infinite = rememberInfiniteTransition(label = "welcome")
    val ipOffset by infinite.animateFloat(
        initialValue = 0f,
        targetValue = -8f,
        animationSpec = infiniteRepeatable(
            animation = tween(2600),
            repeatMode = RepeatMode.Reverse,
        ),
        label = "ip-float",
    )
    val enterPulse by infinite.animateFloat(
        initialValue = 1f,
        targetValue = 1.035f,
        animationSpec = infiniteRepeatable(
            animation = tween(1800),
            repeatMode = RepeatMode.Reverse,
        ),
        label = "enter-pulse",
    )

    val focusTasks = tasks
        .filter { it.status !in DONE_STATUSES }
        .sortedWith(
            compareBy<Task> {
                when (it.status) {
                    TaskStatus.WAITING_CONFIRMATION, TaskStatus.WAITING_REVIEW -> 0
                    TaskStatus.RUNNING, TaskStatus.READY, TaskStatus.VERIFYING -> 1
                    else -> 2
                }
            }.thenBy { it.priority.ordinal }.thenByDescending { it.updatedAt },
        )
        .take(3)
    val importantEvents = events
        .sortedWith(
            compareBy<com.mindflow.app.data.model.EventItem> {
                if (it.status == EventStatus.PENDING) 0 else 1
            }.thenByDescending { it.receivedAt },
        )
        .take(3)
    val pendingCount = tasks.count {
        it.status == TaskStatus.WAITING_CONFIRMATION ||
            it.status == TaskStatus.WAITING_REVIEW ||
            it.status == TaskStatus.RUNNING
    }
    val unread = events.count { it.status == EventStatus.PENDING }
    val dateLabel = LocalDate.now().format(
        DateTimeFormatter.ofPattern("M月d日 EEEE", Locale.SIMPLIFIED_CHINESE),
    )

    LaunchedEffect(Unit) {
        entrance.animateTo(1f, tween(680))
    }

    LaunchedEffect(isDragged, pagerState.currentPage) {
        if (isDragged) userDragged = true
        if (userDragged && !isDragged && pagerState.currentPage == 1) {
            hasSeenBoth = true
        }
    }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(
                Brush.verticalGradient(
                    listOf(Color(0xFF0B0B0C), Color(0xFF07110F)),
                ),
            )
            .graphicsLayer {
                alpha = entrance.value * exit.value
                scaleX = 0.985f + 0.015f * exit.value
                scaleY = 0.985f + 0.015f * exit.value
            }
            .statusBarsPadding()
            .navigationBarsPadding()
            .verticalScroll(rememberScrollState())
            .padding(horizontal = 20.dp, vertical = 16.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Box(
                Modifier
                    .size(34.dp)
                    .background(MindFlowMint, RoundedCornerShape(10.dp)),
                contentAlignment = Alignment.Center,
            ) {
                Text("M", color = MindFlowInk, fontWeight = FontWeight.Bold, fontSize = 14.sp)
            }
            Spacer(Modifier.width(9.dp))
            Column {
                Text("MindFlow", style = MaterialTheme.typography.titleMedium, color = MindFlowText)
                Text(
                    "YOUR DAILY AI",
                    style = MaterialTheme.typography.labelSmall,
                    color = MindFlowTextTertiary,
                    letterSpacing = 1.2.sp,
                )
            }
            Spacer(Modifier.weight(1f))
            Text(dateLabel, color = MindFlowTextTertiary, fontSize = 9.5.sp)
            Spacer(Modifier.width(8.dp))
            Box(
                Modifier
                    .size(30.dp)
                    .background(Color.Transparent, CircleShape)
                    .padding(2.dp),
                contentAlignment = Alignment.Center,
            ) {
                Icon(
                    Icons.Outlined.Apps,
                    contentDescription = null,
                    tint = MindFlowTextSecondary,
                    modifier = Modifier.size(17.dp),
                )
            }
        }

        Spacer(Modifier.height(24.dp))

        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Icon(
                        Icons.Outlined.AutoAwesome,
                        contentDescription = null,
                        tint = MindFlowMint,
                        modifier = Modifier.size(12.dp),
                    )
                    Spacer(Modifier.width(5.dp))
                    Text(
                        "WELCOME BACK",
                        color = MindFlowMint,
                        fontSize = 9.sp,
                        fontWeight = FontWeight.SemiBold,
                        letterSpacing = 1.1.sp,
                    )
                }
                Spacer(Modifier.height(9.dp))
                Text(
                    "你好，$userName。",
                    style = MaterialTheme.typography.headlineLarge,
                    color = MindFlowText,
                )
                Text(
                    "准备好开始今天了吗？",
                    style = MaterialTheme.typography.titleLarge,
                    color = MindFlowMint,
                )
                Spacer(Modifier.height(12.dp))
                Text(
                    "今天有 $pendingCount 件事等你决定，$unread 条重要消息。",
                    style = MaterialTheme.typography.bodySmall,
                    color = MindFlowTextTertiary,
                )
            }
            Spacer(Modifier.width(8.dp))
            Column(horizontalAlignment = Alignment.CenterHorizontally) {
                Box(
                    Modifier
                        .size(122.dp)
                        .background(Color.White, CircleShape),
                    contentAlignment = Alignment.Center,
                ) {
                    Image(
                        painter = painterResource(R.drawable.flow_core),
                        contentDescription = "流核",
                        modifier = Modifier
                            .size(118.dp)
                            .clip(CircleShape)
                            .graphicsLayer { translationY = ipOffset },
                        contentScale = ContentScale.Crop,
                    )
                }
                Spacer(Modifier.height(5.dp))
                Text(
                    "流核 · 在线",
                    color = MindFlowMint,
                    fontSize = 8.5.sp,
                    modifier = Modifier
                        .background(
                            MindFlowMint.copy(alpha = 0.08f),
                            RoundedCornerShape(999.dp),
                        )
                        .padding(horizontal = 8.dp, vertical = 3.dp),
                )
            }
        }

        Spacer(Modifier.height(18.dp))

        Row(verticalAlignment = Alignment.CenterVertically) {
            HorizontalPager(
                state = pagerState,
                pageSpacing = 12.dp,
                contentPadding = PaddingValues(end = 36.dp),
                modifier = Modifier
                    .weight(1f)
                    .height(448.dp),
            ) { page ->
                if (page == 0) {
                    TodayWelcomeCard(
                        tasks = focusTasks,
                        count = pendingCount,
                        active = pagerState.currentPage == 0,
                        onNext = {
                            scope.launch {
                                pagerState.animateScrollToPage(1)
                                hasSeenBoth = true
                            }
                        },
                    )
                } else {
                    MessagesWelcomeCard(
                        events = importantEvents,
                        count = unread,
                        active = pagerState.currentPage == 1,
                    )
                }
            }

            Spacer(Modifier.width(6.dp))

            Box(
                modifier = Modifier
                    .width(48.dp)
                    .height(448.dp),
                contentAlignment = Alignment.Center,
            ) {
                androidx.compose.animation.AnimatedVisibility(
                    visible = hasSeenBoth,
                    enter = fadeIn(tween(260)) + scaleIn(
                        initialScale = 0.75f,
                        animationSpec = tween(320),
                    ),
                    exit = fadeOut(tween(180)),
                ) {
                    Column(
                        modifier = Modifier
                            .graphicsLayer {
                                scaleX = enterPulse
                                scaleY = enterPulse
                            }
                            .width(48.dp)
                            .height(88.dp)
                            .background(MindFlowMint, RoundedCornerShape(24.dp))
                            .clickable {
                                scope.launch {
                                    exit.animateTo(0f, tween(340))
                                    onEnter()
                                }
                            },
                        horizontalAlignment = Alignment.CenterHorizontally,
                        verticalArrangement = Arrangement.Center,
                    ) {
                        Text("进入", color = MindFlowInk, fontSize = 10.sp, fontWeight = FontWeight.SemiBold)
                        Spacer(Modifier.height(4.dp))
                        Icon(
                            Icons.AutoMirrored.Outlined.ArrowForward,
                            contentDescription = "进入 MindFlow",
                            tint = MindFlowInk,
                            modifier = Modifier.size(17.dp),
                        )
                    }
                }
            }
        }

        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(top = 14.dp),
            horizontalArrangement = Arrangement.Center,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            repeat(2) { index ->
                Box(
                    Modifier
                        .padding(horizontal = 3.dp)
                        .height(5.dp)
                        .width(if (pagerState.currentPage == index) 18.dp else 5.dp)
                        .background(
                            if (pagerState.currentPage == index) MindFlowMint else MindFlowTextTertiary.copy(alpha = 0.35f),
                            RoundedCornerShape(999.dp),
                        )
                        .clickable {
                            scope.launch {
                                pagerState.animateScrollToPage(index)
                                if (index == 1) hasSeenBoth = true
                            }
                        },
                )
            }
        }

        Text(
            if (hasSeenBoth) {
                "点击右侧「进入」开始今天的工作"
            } else {
                "查看「重要消息」卡片后，右侧会出现「进入」"
            },
            color = MindFlowTextTertiary,
            fontSize = 9.5.sp,
            modifier = Modifier
                .align(Alignment.CenterHorizontally)
                .padding(top = 18.dp),
        )
        Spacer(Modifier.height(14.dp))
    }
}

@Composable
private fun TodayWelcomeCard(
    tasks: List<Task>,
    count: Int,
    active: Boolean,
    onNext: () -> Unit,
) {
    Box(
        modifier = Modifier
            .fillMaxSize()
            .background(MindFlowMint, RoundedCornerShape(28.dp)),
    ) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(20.dp)
                .graphicsLayer { alpha = if (active) 1f else 0f },
        ) {
            Row {
                Text("01 / TODAY", color = MindFlowInk.copy(alpha = 0.5f), fontSize = 9.sp, letterSpacing = 0.4.sp)
                Spacer(Modifier.weight(1f))
                Text("$count 件", color = MindFlowInk.copy(alpha = 0.5f), fontSize = 9.sp)
            }
            Spacer(Modifier.height(14.dp))
            Row(verticalAlignment = Alignment.Bottom) {
                Text("今日待办", color = MindFlowInk, fontSize = 24.sp, fontWeight = FontWeight.SemiBold)
                Spacer(Modifier.weight(1f))
                Text(
                    count.toString(),
                    color = MindFlowInk,
                    fontSize = 54.sp,
                    lineHeight = 54.sp,
                    fontWeight = FontWeight.Medium,
                    letterSpacing = (-2).sp,
                )
            }
            Text(
                "优先级从待确认、待审核到执行中自动排序。",
                color = MindFlowInk.copy(alpha = 0.55f),
                fontSize = 10.5.sp,
                modifier = Modifier.padding(top = 8.dp),
            )
            Spacer(Modifier.height(9.dp))
            tasks.forEachIndexed { index, task ->
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .background(Color.White.copy(alpha = 0.32f), RoundedCornerShape(12.dp))
                        .padding(9.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Box(
                        Modifier
                            .size(6.dp)
                            .background(statusColor(task.status), CircleShape),
                    )
                    Spacer(Modifier.width(8.dp))
                    Column(Modifier.weight(1f)) {
                        Text(
                            task.title,
                            color = MindFlowInk,
                            fontSize = 10.5.sp,
                            fontWeight = FontWeight.Medium,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                        )
                        Text(
                            "${task.id} · ${task.project}",
                            color = MindFlowInk.copy(alpha = 0.5f),
                            fontSize = 8.5.sp,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                        )
                    }
                    StatusChip(task.status)
                }
                if (index < tasks.lastIndex) Spacer(Modifier.height(7.dp))
            }
            Spacer(Modifier.weight(1f))
            Box(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(12.dp))
                    .background(MindFlowInk.copy(alpha = 0.08f))
                    .clickable(onClick = onNext)
                    .padding(horizontal = 12.dp, vertical = 9.dp),
                contentAlignment = Alignment.CenterStart,
            ) {
                Text(
                    "查看重要消息  →",
                    color = MindFlowInk.copy(alpha = 0.8f),
                    fontSize = 11.sp,
                    fontWeight = FontWeight.Medium,
                )
            }
        }
    }
}

@Composable
private fun MessagesWelcomeCard(
    events: List<com.mindflow.app.data.model.EventItem>,
    count: Int,
    active: Boolean,
) {
    Box(
        modifier = Modifier
            .fillMaxSize()
            .background(MindFlowMint, RoundedCornerShape(28.dp)),
    ) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(20.dp)
                .graphicsLayer { alpha = if (active) 1f else 0f },
        ) {
            Row {
                Text("02 / INBOX", color = MindFlowInk.copy(alpha = 0.5f), fontSize = 9.sp, letterSpacing = 0.4.sp)
                Spacer(Modifier.weight(1f))
                Text("$count 条", color = MindFlowInk.copy(alpha = 0.5f), fontSize = 9.sp)
            }
            Spacer(Modifier.height(14.dp))
            Row(verticalAlignment = Alignment.Bottom) {
                Text("重要消息", color = MindFlowInk, fontSize = 24.sp, fontWeight = FontWeight.SemiBold)
                Spacer(Modifier.weight(1f))
                Text(
                    count.toString(),
                    color = MindFlowInk,
                    fontSize = 54.sp,
                    lineHeight = 54.sp,
                    fontWeight = FontWeight.Medium,
                    letterSpacing = (-2).sp,
                )
            }
            Text(
                "来自通知、钉钉、飞书与 GitHub 的统一事件流。",
                color = MindFlowInk.copy(alpha = 0.55f),
                fontSize = 10.5.sp,
                modifier = Modifier.padding(top = 8.dp),
            )
            Spacer(Modifier.height(9.dp))
            events.forEachIndexed { index, event ->
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .background(Color.White.copy(alpha = 0.32f), RoundedCornerShape(12.dp))
                        .padding(9.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Text(
                        event.source.label,
                        color = MindFlowInk.copy(alpha = 0.65f),
                        fontSize = 8.sp,
                        modifier = Modifier
                            .background(MindFlowInk.copy(alpha = 0.08f), RoundedCornerShape(999.dp))
                            .padding(horizontal = 6.dp, vertical = 3.dp),
                    )
                    Spacer(Modifier.width(8.dp))
                    Column(Modifier.weight(1f)) {
                        Text(
                            event.title,
                            color = MindFlowInk,
                            fontSize = 10.5.sp,
                            fontWeight = FontWeight.Medium,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                        )
                        Text(
                            "${event.app} · ${timeAgo(event.receivedAt)}",
                            color = MindFlowInk.copy(alpha = 0.5f),
                            fontSize = 8.5.sp,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                        )
                    }
                }
                if (index < events.lastIndex) Spacer(Modifier.height(7.dp))
            }
            Spacer(Modifier.weight(1f))
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text("进入后可在消息中心处理", color = MindFlowTextTertiary, fontSize = 9.sp)
                Spacer(Modifier.weight(1f))
                Icon(
                    Icons.AutoMirrored.Outlined.ArrowForward,
                    contentDescription = null,
                    tint = MindFlowTextTertiary,
                    modifier = Modifier.size(15.dp),
                )
            }
        }
    }
}
