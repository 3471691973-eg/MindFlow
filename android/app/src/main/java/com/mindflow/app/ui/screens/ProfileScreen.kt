package com.mindflow.app.ui.screens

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
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.AutoAwesome
import androidx.compose.material.icons.outlined.ChevronRight
import androidx.compose.material.icons.outlined.Description
import androidx.compose.material.icons.outlined.Folder
import androidx.compose.material.icons.outlined.Info
import androidx.compose.material.icons.outlined.Link
import androidx.compose.material.icons.outlined.Lock
import androidx.compose.material.icons.outlined.Logout
import androidx.compose.material.icons.outlined.Memory
import androidx.compose.material.icons.outlined.Notifications
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.mindflow.app.data.model.MemoryStatus
import com.mindflow.app.data.model.SessionState
import com.mindflow.app.ui.MindFlowViewModel
import com.mindflow.app.ui.components.Chip
import com.mindflow.app.ui.components.MindFlowCard
import com.mindflow.app.ui.theme.MindFlowBg
import com.mindflow.app.ui.theme.MindFlowInk
import com.mindflow.app.ui.theme.MindFlowLineSoft
import com.mindflow.app.ui.theme.MindFlowMint
import com.mindflow.app.ui.theme.MindFlowRed
import com.mindflow.app.ui.theme.MindFlowSurface
import com.mindflow.app.ui.theme.MindFlowSurfaceHigh
import com.mindflow.app.ui.theme.MindFlowText
import com.mindflow.app.ui.theme.MindFlowTextSecondary
import com.mindflow.app.ui.theme.MindFlowTextTertiary

@Composable
fun ProfileScreen(
    viewModel: MindFlowViewModel,
    onNavigate: (String) -> Unit,
) {
    val memories by viewModel.memories.collectAsStateWithLifecycle()
    val tasks by viewModel.tasks.collectAsStateWithLifecycle()
    val session by viewModel.session.collectAsStateWithLifecycle()
    val user = (session as? SessionState.LoggedIn)?.user
    var autoExtract by remember { mutableStateOf(true) }
    var useMemory by remember { mutableStateOf(true) }
    var dailyBrief by remember { mutableStateOf(true) }
    var infoText by remember { mutableStateOf<String?>(null) }
    var logoutConfirm by remember { mutableStateOf(false) }

    LazyColumn(
        contentPadding = PaddingValues(horizontal = 18.dp, vertical = 16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        item {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Box(
                    Modifier
                        .size(58.dp)
                        .background(MindFlowMint, CircleShape),
                    contentAlignment = Alignment.Center,
                ) {
                    Text(
                        user?.displayInitial ?: "M",
                        color = MindFlowInk,
                        fontSize = 21.sp,
                        fontWeight = FontWeight.Bold,
                    )
                }
                Spacer(Modifier.width(12.dp))
                Column(Modifier.weight(1f)) {
                    Text(
                        user?.displayName ?: "未登录",
                        style = MaterialTheme.typography.headlineMedium,
                        color = MindFlowText,
                    )
                    Spacer(Modifier.height(2.dp))
                    Text(
                        user?.let { "@${it.username} · ${it.timezone}" } ?: "个人版",
                        style = MaterialTheme.typography.bodySmall,
                        color = MindFlowTextTertiary,
                    )
                }
                Chip("已同步", MindFlowMint)
            }
        }

        item {
            MindFlowCard {
                Row {
                    ProfileMetric("${memories.count { it.status == MemoryStatus.ACTIVE }}", "有效记忆", Modifier.weight(1f))
                    ProfileMetric("2", "项目", Modifier.weight(1f))
                    ProfileMetric("3", "连接", Modifier.weight(1f))
                    ProfileMetric("${tasks.count { it.status !in DONE_STATUSES }}", "未完成", Modifier.weight(1f))
                }
            }
        }

        item {
            Text("AI 设置", style = MaterialTheme.typography.titleLarge, color = MindFlowText)
        }

        item {
            MindFlowCard {
                ToggleRow("自动提取任务", "从消息中识别待办，先确认再创建", autoExtract) {
                    autoExtract = it
                }
                Spacer(Modifier.height(10.dp))
                Box(Modifier.fillMaxWidth().height(1.dp).background(MindFlowLineSoft))
                Spacer(Modifier.height(10.dp))
                ToggleRow("使用项目记忆", "让 AI 参考历史决策和项目上下文", useMemory) {
                    useMemory = it
                }
                Spacer(Modifier.height(10.dp))
                Box(Modifier.fillMaxWidth().height(1.dp).background(MindFlowLineSoft))
                Spacer(Modifier.height(10.dp))
                ToggleRow("每日总结", "每天 21:00 生成当天摘要", dailyBrief) {
                    dailyBrief = it
                }
            }
        }

        item {
            Text("我的空间", style = MaterialTheme.typography.titleLarge, color = MindFlowText)
        }

        item {
            MindFlowCard {
                MenuRow(Icons.Outlined.Memory, "记忆中心", "查看、纠正或删除 AI 记住的内容") {
                    onNavigate("memory")
                }
                MenuDivider()
                MenuRow(Icons.Outlined.Folder, "项目管理", "把消息、任务和记忆归到项目") {
                    onNavigate("projects")
                }
                MenuDivider()
                MenuRow(Icons.Outlined.Description, "每日总结", "今天发生了什么、明天做什么") {
                    onNavigate("brief")
                }
                MenuDivider()
                MenuRow(Icons.Outlined.Link, "连接管理", "通知授权、钉钉、飞书与同步状态") {
                    onNavigate("connections")
                }
            }
        }

        item {
            MindFlowCard {
                MenuRow(Icons.Outlined.Notifications, "通知设置", "提醒类型、免打扰时段") {
                    infoText = "通知设置将在后续版本开放：提醒类型、免打扰时段与重要性阈值。"
                }
                MenuDivider()
                MenuRow(Icons.Outlined.Lock, "隐私与数据", "采集范围、导出、删除数据") {
                    infoText = "登录、AI 对话与长期记忆已接入后端；任务与消息仍为本地演示数据。" +
                        "记忆可在记忆中心逐条删除。采集范围管理与账号注销将在后续版本开放。"
                }
                MenuDivider()
                MenuRow(Icons.Outlined.Info, "关于 MindFlow", "版本 0.9.3 · 个人 AI 助手") {
                    infoText = "MindFlow AI 0.9.3\n个人 AI 助手 MVP\n任务/消息为演示数据，对话与记忆来自后端。"
                }
                MenuDivider()
                MenuRow(Icons.Outlined.Logout, "退出登录", "清除本机令牌并返回登录页") {
                    logoutConfirm = true
                }
            }
        }

        item {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(vertical = 6.dp),
                horizontalArrangement = Arrangement.Center,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Icon(
                    Icons.Outlined.AutoAwesome,
                    contentDescription = null,
                    tint = MindFlowTextTertiary,
                    modifier = Modifier.size(14.dp),
                )
                Spacer(Modifier.width(5.dp))
                Text("MindFlow · 让 AI 理解你正在做什么", color = MindFlowTextTertiary, fontSize = 10.sp)
            }
        }

        item { Spacer(Modifier.height(8.dp)) }
    }

    infoText?.let { text ->
        AlertDialog(
            onDismissRequest = { infoText = null },
            title = { Text("MindFlow") },
            text = { Text(text, color = MindFlowTextSecondary) },
            confirmButton = {
                TextButton(onClick = { infoText = null }) {
                    Text("知道了", color = MindFlowMint)
                }
            },
            containerColor = MindFlowSurface,
        )
    }

    if (logoutConfirm) {
        AlertDialog(
            onDismissRequest = { logoutConfirm = false },
            title = { Text("退出登录？") },
            text = {
                Text(
                    "本机的 access / refresh 令牌会被清除，并返回登录页。服务端保存的对话与记忆不会被删除。",
                    color = MindFlowTextSecondary,
                )
            },
            confirmButton = {
                TextButton(
                    onClick = {
                        logoutConfirm = false
                        viewModel.logout()
                    },
                ) {
                    Text("退出登录", color = MindFlowRed)
                }
            },
            dismissButton = {
                TextButton(onClick = { logoutConfirm = false }) {
                    Text("取消", color = MindFlowTextSecondary)
                }
            },
            containerColor = MindFlowSurface,
        )
    }
}

@Composable
private fun ProfileMetric(value: String, label: String, modifier: Modifier = Modifier) {
    Column(modifier) {
        Text(value, color = MindFlowText, fontSize = 22.sp, fontWeight = FontWeight.SemiBold)
        Spacer(Modifier.height(2.dp))
        Text(label, color = MindFlowTextTertiary, fontSize = 10.sp)
    }
}

@Composable
private fun ToggleRow(
    title: String,
    subtitle: String,
    checked: Boolean,
    onCheckedChange: (Boolean) -> Unit,
) {
    Row(verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f)) {
            Text(title, style = MaterialTheme.typography.bodyMedium, color = MindFlowText)
            Text(subtitle, style = MaterialTheme.typography.labelSmall, color = MindFlowTextTertiary)
        }
        Switch(
            checked = checked,
            onCheckedChange = onCheckedChange,
            colors = SwitchDefaults.colors(
                checkedThumbColor = MindFlowInk,
                checkedTrackColor = MindFlowMint,
                uncheckedThumbColor = MindFlowTextTertiary,
                uncheckedTrackColor = MindFlowSurfaceHigh,
                uncheckedBorderColor = MindFlowLineSoft,
            ),
        )
    }
}

@Composable
private fun MenuRow(
    icon: ImageVector,
    title: String,
    subtitle: String,
    onClick: () -> Unit,
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .clickable(onClick = onClick)
            .padding(vertical = 7.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Box(
            Modifier
                .size(36.dp)
                .background(MindFlowSurfaceHigh, RoundedCornerShape(11.dp)),
            contentAlignment = Alignment.Center,
        ) {
            Icon(icon, contentDescription = null, tint = MindFlowMint, modifier = Modifier.size(18.dp))
        }
        Spacer(Modifier.width(10.dp))
        Column(Modifier.weight(1f)) {
            Text(title, style = MaterialTheme.typography.bodyMedium, color = MindFlowText)
            Text(subtitle, style = MaterialTheme.typography.labelSmall, color = MindFlowTextTertiary)
        }
        Icon(
            Icons.Outlined.ChevronRight,
            contentDescription = null,
            tint = MindFlowTextTertiary,
            modifier = Modifier.size(17.dp),
        )
    }
}

@Composable
private fun MenuDivider() {
    Box(
        Modifier
            .fillMaxWidth()
            .padding(vertical = 2.dp)
            .height(1.dp)
            .background(MindFlowBg),
    )
}
