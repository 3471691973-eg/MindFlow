package com.mindflow.app.data.dws

import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.flow
import kotlinx.serialization.json.JsonObject

/**
 * Deterministic DWS gateway used when the native bridge is not bundled.
 *
 * This is a test seam, not a claim that real DingTalk was accessed. The UI
 * marks [isMock] and the sync repository reports the same status to the user.
 */
class MockDwsGateway : DwsGateway {

    override val isMock: Boolean = true

    private val conversations = listOf(
        DwsConversation("mock:cid-project", "Aurora 项目群", "group"),
        DwsConversation("mock:cid-ops", "线上告警群", "group"),
        DwsConversation("mock:uid-lin", "林深", "direct"),
    )

    override suspend fun status(): DwsStatus = DwsStatus(
        connected = false,
        account = DwsAccount(displayName = "Mock DWS", status = "mock"),
        backend = "mock",
        isMock = true,
        version = "mock",
        message = "DWS 原生桥未打包；当前使用 Mock 数据验证同步链路。",
    )

    override suspend fun listConversations(): List<DwsConversation> = conversations

    override suspend fun syncHistory(
        conversationId: String,
        cursor: String?,
        limit: Int,
    ): DwsHistoryPage {
        val start = cursor?.toLongOrNull() ?: 0L
        val batch = (start until start + 3).map { index ->
            DwsMessage(
                externalId = "mock:$conversationId:$index",
                conversationId = conversationId,
                conversationType = conversations.firstOrNull { it.id == conversationId }?.type ?: "group",
                conversationName = conversations.firstOrNull { it.id == conversationId }?.name.orEmpty(),
                senderName = if (index % 2L == 0L) "张三" else "李四",
                content = "Mock DWS 历史消息 #$index：项目评审与任务上下文。",
                sentAt = 1_766_000_000_000L + index * 60_000L,
                rawMetadata = JsonObject(emptyMap()),
            )
        }
        val next = start + 3
        val hasMore = next < 6L
        return DwsHistoryPage(
            messages = batch.take(limit.coerceAtLeast(1)),
            complete = !hasMore,
            hasMore = hasMore,
            nextCursor = if (hasMore) next.toString() else null,
            stopReason = if (hasMore) "page_limit" else "source_complete",
        )
    }

    override fun subscribe(conversationIds: Set<String>): Flow<DwsMessage> = flow {
        var index = 0
        while (true) {
            delay(8_000)
            val conversationId = conversationIds.firstOrNull() ?: "mock:cid-project"
            index += 1
            emit(
                DwsMessage(
                    externalId = "mock:$conversationId:live:$index",
                    conversationId = conversationId,
                    conversationType = "group",
                    conversationName = "Aurora 项目群",
                    senderName = "实时消息",
                    content = "Mock DWS 实时事件 #$index。",
                    sentAt = System.currentTimeMillis(),
                    rawMetadata = JsonObject(emptyMap()),
                )
            )
        }
    }

    override suspend fun close() = Unit
}
