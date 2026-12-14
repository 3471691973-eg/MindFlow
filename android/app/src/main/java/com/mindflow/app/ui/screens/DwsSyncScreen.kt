package com.mindflow.app.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.mindflow.app.data.dws.DwsConversation
import com.mindflow.app.data.dws.DwsMessage
import com.mindflow.app.data.remote.dto.MessageInsightDto
import com.mindflow.app.ui.MindFlowViewModel
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

@Composable
fun DwsSyncScreen(
    viewModel: MindFlowViewModel,
    onBack: () -> Unit = {},
) {
    val state by viewModel.dwsState.collectAsStateWithLifecycle()
    val conversations by viewModel.dwsConversations.collectAsState(initial = emptyList())
    val messages by viewModel.dwsRecentMessages.collectAsState(initial = emptyList())
    val pending by viewModel.dwsPendingUploads.collectAsState(initial = 0)
    val failed by viewModel.dwsFailedUploads.collectAsState(initial = 0)
    val insights by viewModel.dwsInsights.collectAsStateWithLifecycle()

    Column(
        modifier = Modifier
            .fillMaxSize()
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Text("钉钉 DWS 采集", style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
        Text(
            buildString {
                append("后端=").append(state.status.backend).append(" · ")
                if (state.status.isMock) {
                    append("Mock DWS（未打包原生桥）")
                } else {
                    append("Native DWS")
                    if (state.status.version.isNotBlank()) append(" v").append(state.status.version)
                }
            },
            style = MaterialTheme.typography.bodySmall,
        )
        if (state.status.message.isNotBlank()) {
            Text(state.status.message, style = MaterialTheme.typography.bodySmall)
        }
        Text("Outbox：待上传 $pending · 失败 $failed", style = MaterialTheme.typography.bodySmall)

        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Button(onClick = { viewModel.refreshDws() }) { Text("刷新") }
            Button(
                onClick = {
                    if (state.realtimeActive) viewModel.stopDwsRealtime()
                    else viewModel.startDwsRealtime()
                },
            ) {
                Text(if (state.realtimeActive) "停止实时" else "开始实时")
            }
            OutlinedButton(onClick = { viewModel.uploadDwsPending() }) { Text("上传") }
        }

        if (state.syncing) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                CircularProgressIndicator(modifier = Modifier.width(18.dp).height(18.dp), strokeWidth = 2.dp)
                Spacer(Modifier.width(8.dp))
                Text("同步中：${state.pagesFetched} 页 / ${state.messagesReceived} 条")
            }
        } else {
            Text(
                buildString {
                    append("最近同步：")
                    append(state.lastComplete?.let { if (it) "完整" else "不完整" } ?: "无")
                    state.lastStopReason?.let { append(" · $it") }
                },
                style = MaterialTheme.typography.bodySmall,
            )
        }
        state.lastError?.let { Text("错误：$it", color = MaterialTheme.colorScheme.error) }

        Text("会话范围", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
        LazyColumn(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            items(conversations, key = { it.id }) { conversation ->
                ConversationCard(
                    conversation = conversation,
                    onToggle = { viewModel.setDwsConversationEnabled(conversation.id, it) },
                    onSync = { viewModel.syncDwsHistory(conversation.id) },
                )
            }
            item {
                Text(
                    "AI 候选${if (insights.isEmpty()) "（暂无，后端分析后出现）" else "（${insights.size}）"}",
                    style = MaterialTheme.typography.titleMedium,
                    fontWeight = FontWeight.SemiBold,
                )
                Spacer(Modifier.height(4.dp))
            }
            items(insights, key = { "insight-${it.id}" }) { insight ->
                InsightCard(
                    insight = insight,
                    onConfirm = { viewModel.confirmDwsInsight(insight.id) },
                    onIgnore = { viewModel.ignoreDwsInsight(insight.id) },
                )
            }
            item {
                Text("最近消息", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
                Spacer(Modifier.height(4.dp))
            }
            items(messages.take(30), key = { it.externalId }) { message ->
                MessageCard(message)
            }
        }
    }
}

@Composable
private fun ConversationCard(
    conversation: DwsConversation,
    onToggle: (Boolean) -> Unit,
    onSync: () -> Unit,
) {
    Card(modifier = Modifier.fillMaxWidth()) {
        Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text(conversation.name, fontWeight = FontWeight.SemiBold)
                    Text(
                        "${conversation.type} · ${conversation.id}",
                        style = MaterialTheme.typography.bodySmall,
                    )
                }
                Switch(checked = conversation.enabled, onCheckedChange = onToggle)
            }
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(
                    conversation.lastSyncAt?.let { "上次同步 ${formatTime(it)}" } ?: "尚未同步",
                    style = MaterialTheme.typography.bodySmall,
                    modifier = Modifier.weight(1f),
                )
                OutlinedButton(onClick = onSync, enabled = conversation.enabled) { Text("同步历史") }
            }
        }
    }
}

@Composable
private fun InsightCard(
    insight: MessageInsightDto,
    onConfirm: () -> Unit,
    onIgnore: () -> Unit,
) {
    Card(modifier = Modifier.fillMaxWidth()) {
        Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Text(insight.title.ifBlank { insight.kind }, fontWeight = FontWeight.SemiBold)
            if (insight.content.isNotBlank()) {
                Text(insight.content, style = MaterialTheme.typography.bodyMedium)
            }
            Text(
                "${insight.kind} · 置信度 ${(insight.confidence * 100).toInt()}%",
                style = MaterialTheme.typography.labelSmall,
            )
            if (insight.reason.isNotBlank()) {
                Text(insight.reason, style = MaterialTheme.typography.bodySmall)
            }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(onClick = onConfirm) { Text(if (insight.kind == "memory") "记住" else "采纳") }
                TextButton(onClick = onIgnore) { Text("忽略") }
            }
        }
    }
}

@Composable
private fun MessageCard(message: DwsMessage) {
    Card(modifier = Modifier.fillMaxWidth()) {
        Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(2.dp)) {
            Text(
                "${message.conversationName.ifBlank { message.conversationId }} · " +
                    (message.senderName ?: "未知发送者"),
                style = MaterialTheme.typography.bodySmall,
            )
            Text(message.content.ifBlank { "[${message.messageType}]" })
            Text(
                "${formatTime(message.sentAt)} · ${message.contentStatus}",
                style = MaterialTheme.typography.labelSmall,
            )
        }
    }
}

private fun formatTime(epochMillis: Long): String =
    SimpleDateFormat("MM-dd HH:mm", Locale.getDefault()).format(Date(epochMillis))
