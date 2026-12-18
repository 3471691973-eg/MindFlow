package com.mindflow.app.ui.screens

import androidx.compose.foundation.background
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
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.mindflow.app.data.dws.DwsConversation
import com.mindflow.app.data.dws.DwsMessage
import com.mindflow.app.data.remote.dto.MessageInsightDto
import com.mindflow.app.data.repository.DwsSyncState
import com.mindflow.app.ui.MindFlowViewModel
import com.mindflow.app.ui.components.glassTextFieldColors
import com.mindflow.app.ui.theme.MindFlowMint
import com.mindflow.app.ui.theme.MindFlowSurface
import com.mindflow.app.ui.theme.MindFlowText
import com.mindflow.app.ui.theme.MindFlowTextTertiary
import com.mindflow.app.util.DwsAuthorizationFormat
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
    val blocked by viewModel.dwsBlockedUploads.collectAsState(initial = 0)
    val insights by viewModel.dwsInsights.collectAsStateWithLifecycle()

    DwsSyncContent(
        state = state,
        conversations = conversations,
        messages = messages,
        pending = pending,
        failed = failed,
        blocked = blocked,
        insights = insights,
        onRefresh = { viewModel.refreshDws() },
        onToggleRealtime = {
            if (state.realtimeActive) viewModel.stopDwsRealtime() else viewModel.startDwsRealtime()
        },
        onUpload = { viewModel.uploadDwsPending() },
        onGrant = { id -> viewModel.grantDwsConversation(id) },
        onUpdatePermissions = { id, collection, upload, ai ->
            viewModel.updateDwsPermissions(id, collection, upload, ai)
        },
        onPause = { id -> viewModel.pauseDwsConversation(id) },
        onResume = { id -> viewModel.resumeDwsConversation(id) },
        onRevoke = { id, reason -> viewModel.revokeDwsConversation(id, reason) },
        onSyncHistory = { id -> viewModel.syncDwsHistory(id) },
        onConfirmInsight = { id -> viewModel.confirmDwsInsight(id) },
        onIgnoreInsight = { id -> viewModel.ignoreDwsInsight(id) },
        onClearAuthMessage = { viewModel.clearDwsAuthMessage() },
    )
}

@Composable
fun DwsSyncContent(
    state: DwsSyncState,
    conversations: List<DwsConversation>,
    messages: List<DwsMessage>,
    pending: Int,
    failed: Int,
    blocked: Int,
    insights: List<MessageInsightDto>,
    onRefresh: () -> Unit,
    onToggleRealtime: () -> Unit,
    onUpload: () -> Unit,
    onGrant: (String) -> Unit,
    onUpdatePermissions: (String, Boolean, Boolean, Boolean) -> Unit,
    onPause: (String) -> Unit,
    onResume: (String) -> Unit,
    onRevoke: (String, String) -> Unit,
    onSyncHistory: (String) -> Unit,
    onConfirmInsight: (Long) -> Unit,
    onIgnoreInsight: (Long) -> Unit,
    onClearAuthMessage: () -> Unit,
    initialRevokeTarget: DwsConversation? = null,
) {
    var revokeTarget by remember { mutableStateOf(initialRevokeTarget) }
    var revokeReason by remember { mutableStateOf("") }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Text("钉钉 DWS 会话授权与采集", style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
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
        Text(
            "Outbox：待上传 $pending · 失败 $failed · 权限阻止 $blocked（仅已授权采集+上传的会话会上传）",
            style = MaterialTheme.typography.bodySmall,
        )

        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Button(onClick = onRefresh, enabled = !state.authBusy) { Text("刷新") }
            Button(onClick = onToggleRealtime) {
                Text(if (state.realtimeActive) "停止实时" else "开始实时")
            }
            OutlinedButton(onClick = onUpload, enabled = pending > 0) { Text("上传") }
        }

        state.authMessage?.let { message ->
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(
                    message,
                    color = MindFlowMint,
                    style = MaterialTheme.typography.bodySmall,
                    modifier = Modifier.weight(1f),
                )
                TextButton(onClick = onClearAuthMessage) { Text("知道了") }
            }
        }
        state.authError?.let { error ->
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(
                    "授权操作失败：$error",
                    color = MaterialTheme.colorScheme.error,
                    style = MaterialTheme.typography.bodySmall,
                    modifier = Modifier.weight(1f),
                )
                TextButton(onClick = onClearAuthMessage) { Text("关闭") }
            }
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

        Text(
            "会话权限（授权与同步状态独立；新会话默认未授权）",
            style = MaterialTheme.typography.titleMedium,
            fontWeight = FontWeight.SemiBold,
        )
        if (conversations.isEmpty()) {
            Text("暂无可管理的 DWS 会话。请先完成 DWS 授权并刷新。", style = MaterialTheme.typography.bodySmall)
        }
        LazyColumn(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            items(conversations, key = { it.id }) { conversation ->
                AuthorizationConversationCard(
                    conversation = conversation,
                    syncing = state.syncing && state.syncingConversationId == conversation.id,
                    busy = state.authBusy || state.syncing,
                    onGrant = { onGrant(conversation.id) },
                    onUpdatePermissions = { collection, upload, ai ->
                        onUpdatePermissions(conversation.id, collection, upload, ai)
                    },
                    onPause = { onPause(conversation.id) },
                    onResume = { onResume(conversation.id) },
                    onRevoke = {
                        revokeReason = ""
                        revokeTarget = conversation
                    },
                    onSync = { onSyncHistory(conversation.id) },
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
                    onConfirm = { onConfirmInsight(insight.id) },
                    onIgnore = { onIgnoreInsight(insight.id) },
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

    revokeTarget?.let { target ->
        androidx.compose.ui.window.Dialog(
            onDismissRequest = { if (initialRevokeTarget == null) revokeTarget = null },
        ) {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .background(MindFlowSurface, androidx.compose.foundation.shape.RoundedCornerShape(24.dp))
                    .padding(18.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                Text("确认撤销会话授权？", style = MaterialTheme.typography.titleMedium, color = MindFlowText)
                RevokeConversationForm(
                    conversationName = target.name,
                    initialReason = revokeReason,
                    onCancel = { revokeTarget = null },
                    onConfirm = { reason ->
                        onRevoke(target.id, reason)
                        revokeTarget = null
                        revokeReason = ""
                    },
                )
            }
        }
    }
}

@Composable
fun RevokeConversationForm(
    conversationName: String,
    initialReason: String = "",
    busy: Boolean = false,
    onCancel: () -> Unit,
    onConfirm: (String) -> Unit,
) {
    var reason by remember(initialReason) { mutableStateOf(initialReason) }
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Text(conversationName, style = MaterialTheme.typography.titleMedium, color = MindFlowText)
        Text(
            "撤销后将停止该会话的新增采集、阻止待上传 Outbox 与后续 AI 分析，并取消未执行的分析任务。已上传的历史消息不会被自动删除。",
            style = MaterialTheme.typography.bodySmall,
            color = MindFlowTextTertiary,
        )
        OutlinedTextField(
            value = reason,
            onValueChange = { reason = it },
            label = { Text("撤销原因（可选）") },
            minLines = 2,
            modifier = Modifier.fillMaxWidth(),
            colors = glassTextFieldColors(),
        )
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            TextButton(onClick = onCancel, enabled = !busy) { Text("取消") }
            Button(
                onClick = { onConfirm(reason) },
                enabled = !busy,
            ) { Text("确认撤销") }
        }
    }
}

@Composable
private fun AuthorizationConversationCard(
    conversation: DwsConversation,
    syncing: Boolean,
    busy: Boolean,
    onGrant: () -> Unit,
    onUpdatePermissions: (Boolean, Boolean, Boolean) -> Unit,
    onPause: () -> Unit,
    onResume: () -> Unit,
    onRevoke: () -> Unit,
    onSync: () -> Unit,
) {
    val effectiveStatus = DwsAuthorizationFormat.effectiveStatus(
        conversation.authStatus, conversation.isAvailable
    )
    val canCollect = DwsAuthorizationFormat.canCollect(conversation)
    val isAuthorized = effectiveStatus == DwsAuthorizationFormat.AUTHORIZED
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
                FilterChip(
                    selected = isAuthorized,
                    onClick = {},
                    label = { Text(DwsAuthorizationFormat.statusLabel(effectiveStatus)) },
                    colors = FilterChipDefaults.filterChipColors(
                        selectedContainerColor = MindFlowMint.copy(alpha = 0.16f),
                        selectedLabelColor = MindFlowMint,
                    ),
                )
            }
            Text(
                "同步状态：" + DwsAuthorizationFormat.syncStateLabel(conversation, syncing),
                style = MaterialTheme.typography.bodySmall,
            )
            Text(
                conversation.lastSyncAt?.let { "最后同步：${formatTime(it)}" } ?: "尚未同步",
                style = MaterialTheme.typography.labelSmall,
                color = MindFlowTextTertiary,
            )
            conversation.lastSyncError?.takeIf { it.isNotBlank() }?.let { error ->
                Text(
                    "同步错误：$error",
                    style = MaterialTheme.typography.labelSmall,
                    color = MaterialTheme.colorScheme.error,
                )
            }
            if (!conversation.isAvailable) {
                Text(
                    "该会话当前在 DWS 中不可用；权限已暂停生效。",
                    style = MaterialTheme.typography.labelSmall,
                    color = MaterialTheme.colorScheme.error,
                )
            }
            if (isAuthorized) {
                PermissionToggleRow(
                    label = "采集权限",
                    checked = conversation.collectionEnabled,
                    enabled = !busy,
                    onCheckedChange = { collection ->
                        onUpdatePermissions(
                            collection,
                            if (collection) conversation.uploadEnabled else false,
                            if (collection) conversation.aiAnalysisEnabled else false,
                        )
                    },
                )
                PermissionToggleRow(
                    label = "上传权限",
                    checked = conversation.uploadEnabled,
                    enabled = !busy && conversation.collectionEnabled,
                    onCheckedChange = { upload ->
                        onUpdatePermissions(
                            conversation.collectionEnabled,
                            upload,
                            if (upload) conversation.aiAnalysisEnabled else false,
                        )
                    },
                )
                PermissionToggleRow(
                    label = "AI 分析权限（同意发送到后端模型）",
                    checked = conversation.aiAnalysisEnabled,
                    enabled = !busy && conversation.collectionEnabled && conversation.uploadEnabled,
                    onCheckedChange = { ai ->
                        onUpdatePermissions(
                            conversation.collectionEnabled,
                            conversation.uploadEnabled,
                            ai,
                        )
                    },
                )
            } else {
                Text(
                    when (effectiveStatus) {
                        DwsAuthorizationFormat.UNAUTHORIZED -> "未授权：不采集、不上传、不分析"
                        DwsAuthorizationFormat.PAUSED -> "已暂停：保留权限配置但不执行采集/上传/分析"
                        DwsAuthorizationFormat.REVOKED -> "已撤销：权限已清空，需重新授权"
                        else -> ""
                    },
                    style = MaterialTheme.typography.labelSmall,
                    color = MindFlowTextTertiary,
                )
            }
            Spacer(Modifier.height(4.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                when (effectiveStatus) {
                    DwsAuthorizationFormat.UNAUTHORIZED, DwsAuthorizationFormat.REVOKED -> {
                        Button(onClick = onGrant, enabled = !busy) { Text("授权会话") }
                    }
                    DwsAuthorizationFormat.AUTHORIZED -> {
                        OutlinedButton(onClick = onPause, enabled = !busy) { Text("暂停") }
                    }
                    DwsAuthorizationFormat.PAUSED -> {
                        Button(onClick = onResume, enabled = !busy) { Text("恢复") }
                    }
                    else -> Unit
                }
                if (effectiveStatus != DwsAuthorizationFormat.UNAUTHORIZED &&
                    effectiveStatus != DwsAuthorizationFormat.REVOKED
                ) {
                    OutlinedButton(onClick = onRevoke, enabled = !busy) { Text("撤销") }
                }
                OutlinedButton(
                    onClick = onSync,
                    enabled = canCollect && !busy && !syncing,
                ) { Text("同步历史") }
            }
            if (!canCollect && effectiveStatus == DwsAuthorizationFormat.AUTHORIZED) {
                Text(
                    "开启采集权限后才能同步历史消息。",
                    style = MaterialTheme.typography.labelSmall,
                    color = MindFlowTextTertiary,
                )
            }
        }
    }
}

@Composable
private fun PermissionToggleRow(
    label: String,
    checked: Boolean,
    enabled: Boolean,
    onCheckedChange: (Boolean) -> Unit,
) {
    Row(verticalAlignment = Alignment.CenterVertically) {
        Text(
            label,
            style = MaterialTheme.typography.bodySmall,
            modifier = Modifier.weight(1f),
        )
        Switch(
            checked = checked,
            onCheckedChange = onCheckedChange,
            enabled = enabled,
            modifier = Modifier.testTag("toggle_$label"),
        )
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
