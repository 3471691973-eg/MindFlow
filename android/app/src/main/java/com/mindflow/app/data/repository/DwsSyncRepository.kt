package com.mindflow.app.data.repository

import androidx.room.withTransaction
import com.mindflow.app.data.dws.DwsConversation
import com.mindflow.app.data.dws.DwsGateway
import com.mindflow.app.data.dws.DwsHistoryPage
import com.mindflow.app.data.dws.DwsMapper
import com.mindflow.app.data.dws.DwsMessage
import com.mindflow.app.data.dws.DwsStatus
import com.mindflow.app.data.local.DwsAccountEntity
import com.mindflow.app.data.local.DwsConversationEntity
import com.mindflow.app.data.local.DwsCursorEntity
import com.mindflow.app.data.local.DwsOutboxEntity
import com.mindflow.app.data.local.MindFlowDatabase
import com.mindflow.app.data.remote.MindFlowApis
import com.mindflow.app.data.remote.dto.MessageIngestItem
import com.mindflow.app.data.remote.dto.MessageIngestRequest
import com.mindflow.app.data.remote.dto.MessageInsightDto
import com.mindflow.app.data.remote.dto.MessageSyncRequest
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.serialization.json.Json

data class DwsSyncState(
    val status: DwsStatus = DwsStatus(),
    val syncing: Boolean = false,
    val realtimeActive: Boolean = false,
    val lastComplete: Boolean? = null,
    val lastStopReason: String? = null,
    val lastError: String? = null,
    val lastSyncedConversation: String? = null,
    val pagesFetched: Int = 0,
    val messagesReceived: Int = 0,
)

data class DwsSyncOutcome(
    val fetched: Int = 0,
    val created: Int = 0,
    val complete: Boolean = false,
    val stopReason: String? = null,
    val failures: List<String> = emptyList(),
)

class DwsSyncRepository(
    private val database: MindFlowDatabase,
    private val api: MindFlowApis?,
    private val gateway: DwsGateway,
) {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private val json = Json {
        ignoreUnknownKeys = true
        encodeDefaults = true
        explicitNulls = false
    }

    private val conversationDao = database.dwsConversationDao()
    private val messageDao = database.dwsMessageDao()
    private val cursorDao = database.dwsCursorDao()
    private val outboxDao = database.dwsOutboxDao()
    private val accountDao = database.dwsAccountDao()

    private val _state = MutableStateFlow(DwsSyncState())
    val state: StateFlow<DwsSyncState> = _state.asStateFlow()

    private val _insights = MutableStateFlow<List<MessageInsightDto>>(emptyList())
    val insights: StateFlow<List<MessageInsightDto>> = _insights.asStateFlow()

    val conversations: Flow<List<DwsConversation>> =
        conversationDao.observeAll().map { rows -> rows.map(DwsMapper::conversation) }

    val recentMessages: Flow<List<DwsMessage>> =
        messageDao.observeRecent().map { rows -> rows.map(DwsMapper::message) }

    val pendingUploads: Flow<Int> = outboxDao.observePendingCount()
    val failedUploads: Flow<Int> = outboxDao.observeFailedCount()

    private var realtimeJob: Job? = null

    init {
        scope.launch {
            refreshStatus()
            loadConversations()
            loadInsights()
        }
    }

    suspend fun loadInsights() {
        val apis = api ?: return
        runCatching { apis.messages.insights().results }.onSuccess { _insights.value = it }
    }

    suspend fun confirmInsight(id: Long) {
        val apis = api ?: return
        runCatching { apis.messages.confirmInsight(id) }.onSuccess {
            _insights.update { list -> list.filterNot { item -> item.id == id } }
        }
    }

    suspend fun ignoreInsight(id: Long) {
        val apis = api ?: return
        runCatching { apis.messages.ignoreInsight(id) }.onSuccess {
            _insights.update { list -> list.filterNot { item -> item.id == id } }
        }
    }

    fun messages(conversationId: String): Flow<List<DwsMessage>> =
        messageDao.observeConversation(conversationId).map { rows -> rows.map(DwsMapper::message) }

    suspend fun refreshStatus() {
        val status = runCatching { gateway.status() }.getOrElse {
            DwsStatus(
                connected = false,
                backend = "error",
                isMock = gateway.isMock,
                message = it.message ?: "DWS 状态读取失败",
            )
        }
        accountDao.upsert(
            DwsAccountEntity(
                id = 1,
                displayName = status.account.displayName,
                status = status.account.status,
                backend = status.backend,
                isMock = status.isMock,
            )
        )
        if (!status.isMock) {
            // Mock rows must never be presented or uploaded as real DWS data.
            database.withTransaction {
                conversationDao.clearMock()
                messageDao.clearMock()
                cursorDao.clearMock()
                outboxDao.clearMock()
            }
        }
        _state.update { it.copy(status = status) }
    }

    suspend fun loadConversations() {
        val remote = runCatching { gateway.listConversations() }.getOrElse { emptyList() }
        if (remote.isEmpty()) return
        val existing = conversationDao.all().associateBy { it.id }
        conversationDao.upsertAll(
            remote.map { item ->
                DwsConversationEntity(
                    id = item.id,
                    name = item.name,
                    type = item.type,
                    enabled = existing[item.id]?.enabled ?: false,
                    lastSyncAt = existing[item.id]?.lastSyncAt,
                    lastMessageAt = existing[item.id]?.lastMessageAt,
                    unreadCount = existing[item.id]?.unreadCount ?: item.unreadCount,
                )
            }
        )
    }

    suspend fun setConversationEnabled(id: String, enabled: Boolean) {
        conversationDao.setEnabled(id, enabled)
    }

    suspend fun syncHistory(conversationId: String): DwsSyncOutcome {
        if (_state.value.syncing) return DwsSyncOutcome(stopReason = "already_running")
        _state.update {
            it.copy(
                syncing = true,
                lastError = null,
                lastSyncedConversation = conversationId,
                pagesFetched = 0,
                messagesReceived = 0,
            )
        }

        var cursor = cursorDao.get(SOURCE, conversationId)?.cursor
        var fetched = 0
        var created = 0
        var pages = 0
        var complete = false
        var stopReason: String? = null
        val failures = mutableListOf<String>()

        try {
            do {
                val page = gateway.syncHistory(conversationId, cursor, HISTORY_PAGE_SIZE)
                fetched += page.messages.size
                created += persistPage(conversationId, page)
                pages += 1
                _state.update {
                    it.copy(
                        pagesFetched = pages,
                        messagesReceived = it.messagesReceived + page.messages.size,
                    )
                }
                failures += page.failures
                complete = page.complete
                stopReason = page.stopReason
                cursor = page.nextCursor
                if (page.messages.isEmpty()) break
                if (!page.hasMore || page.complete || cursor.isNullOrBlank()) break
            } while (pages < MAX_PAGES)

            conversationDao.markSynced(conversationId, System.currentTimeMillis())
            _state.update {
                it.copy(
                    syncing = false,
                    lastComplete = complete && failures.isEmpty(),
                    lastStopReason = stopReason,
                    lastError = failures.firstOrNull(),
                    messagesReceived = fetched,
                    pagesFetched = pages,
                )
            }
            reportSync(
                conversationId = conversationId,
                status = when {
                    failures.isNotEmpty() -> "partial"
                    complete -> "succeeded"
                    else -> "partial"
                },
                fetched = fetched,
                created = created,
                complete = complete,
                errorMessage = failures.firstOrNull(),
            )
            uploadPending()
            return DwsSyncOutcome(fetched, created, complete, stopReason, failures)
        } catch (exc: CancellationException) {
            _state.update { it.copy(syncing = false, lastError = "同步已取消") }
            throw exc
        } catch (exc: Exception) {
            _state.update {
                it.copy(
                    syncing = false,
                    lastComplete = false,
                    lastError = exc.message ?: "历史同步失败",
                )
            }
            reportSync(
                conversationId = conversationId,
                status = "failed",
                fetched = fetched,
                created = created,
                complete = false,
                errorMessage = exc.message,
            )
            return DwsSyncOutcome(fetched, created, false, "failed", listOfNotNull(exc.message))
        }
    }

    suspend fun startRealtime() {
        if (realtimeJob?.isActive == true) return
        val ids = conversationDao.enabled().map { it.id }.toSet()
        if (ids.isEmpty()) {
            _state.update { it.copy(lastError = "没有启用的会话") }
            return
        }
        _state.update { it.copy(realtimeActive = true, lastError = null) }
        realtimeJob = scope.launch {
            try {
                gateway.subscribe(ids).collect { message ->
                    val inserted = persistMessage(message)
                    if (inserted) uploadPending()
                }
            } catch (exc: CancellationException) {
                throw exc
            } catch (exc: Exception) {
                _state.update { it.copy(lastError = exc.message ?: "实时订阅失败") }
            } finally {
                _state.update { it.copy(realtimeActive = false) }
            }
        }
    }

    fun stopRealtime() {
        realtimeJob?.cancel()
        realtimeJob = null
        _state.update { it.copy(realtimeActive = false) }
    }

    suspend fun uploadPending(): Int {
        if (gateway.isMock) return 0
        val apis = api ?: return 0
        val rows = outboxDao.pending(UPLOAD_BATCH)
        if (rows.isEmpty()) return 0
        var uploaded = 0
        rows.groupBy { it.source }.forEach { (source, batch) ->
            val items = batch.mapNotNull { row ->
                runCatching {
                    json.decodeFromString(MessageIngestItem.serializer(), row.payloadJson)
                }.getOrNull()
            }
            if (items.isEmpty()) return@forEach
            try {
                val response = apis.messages.ingest(MessageIngestRequest(source, items))
                val byClient = batch.mapNotNull { row ->
                    val item = runCatching {
                        json.decodeFromString(MessageIngestItem.serializer(), row.payloadJson)
                    }.getOrNull()
                    item?.client_message_id?.let { it to row }
                }.toMap()
                response.results.forEach { result ->
                    val row = result.client_message_id?.let { byClient[it] } ?: return@forEach
                    when (result.status) {
                        "created", "duplicate" -> {
                            outboxDao.mark(row.id, "uploaded", null)
                            messageDao.markSyncStatus(row.source, row.externalId, "uploaded")
                            uploaded += 1
                        }
                        else -> {
                            outboxDao.mark(
                                row.id,
                                "failed",
                                result.error_code ?: "rejected",
                            )
                            messageDao.markSyncStatus(row.source, row.externalId, "failed")
                        }
                    }
                }
            } catch (exc: CancellationException) {
                throw exc
            } catch (exc: Exception) {
                batch.forEach { row ->
                    outboxDao.retry(row.id, exc.message ?: "upload_failed")
                }
            }
        }
        if (uploaded > 0) outboxDao.clearUploaded()
        return uploaded
    }

    suspend fun reportSync(
        conversationId: String?,
        status: String,
        fetched: Int,
        created: Int,
        complete: Boolean,
        errorMessage: String?,
    ) {
        val apis = api ?: return
        runCatching {
            apis.messages.reportSync(
                MessageSyncRequest(
                    source = SOURCE,
                    mode = "history",
                    conversation_id = conversationId,
                    status = status,
                    items_fetched = fetched,
                    items_created = created,
                    failures = if (complete) 0 else 1,
                    complete = complete,
                    error_code = if (errorMessage == null) null else "sync_partial",
                    error_message = errorMessage,
                )
            )
        }
    }

    fun close() {
        stopRealtime()
        scope.cancel()
    }

    private suspend fun persistPage(conversationId: String, page: DwsHistoryPage): Int {
        if (page.messages.isEmpty()) {
            cursorDao.upsert(
                DwsCursorEntity(
                    source = SOURCE,
                    conversationId = conversationId,
                    cursor = page.nextCursor,
                    complete = page.complete,
                )
            )
            return 0
        }
        var created = 0
        database.withTransaction {
            val entities = page.messages.map(DwsMapper::entity)
            val rowIds = messageDao.insertAll(entities)
            val newRows = entities.filterIndexed { index, _ ->
                rowIds.getOrNull(index)?.let { it != -1L } ?: false
            }
            created = newRows.size
            newRows.forEach { entity ->
                outboxDao.enqueue(
                    DwsOutboxEntity(
                        source = SOURCE,
                        externalId = entity.externalId,
                        payloadJson = json.encodeToString(
                            MessageIngestItem.serializer(),
                            DwsMapper.ingestItem(entity),
                        ),
                    )
                )
            }
            cursorDao.upsert(
                DwsCursorEntity(
                    source = SOURCE,
                    conversationId = conversationId,
                    cursor = page.nextCursor,
                    complete = page.complete,
                )
            )
            page.messages.maxOfOrNull { it.sentAt }?.let { latest ->
                conversationDao.markMessage(conversationId, latest)
            }
        }
        return created
    }

    private suspend fun persistMessage(message: DwsMessage): Boolean {
        var inserted = false
        database.withTransaction {
            val entity = DwsMapper.entity(message)
            val rowId = messageDao.insertAll(listOf(entity)).firstOrNull()
            if (rowId != null && rowId != -1L) {
                inserted = true
                outboxDao.enqueue(
                    DwsOutboxEntity(
                        source = SOURCE,
                        externalId = entity.externalId,
                        payloadJson = json.encodeToString(
                            MessageIngestItem.serializer(),
                            DwsMapper.ingestItem(entity),
                        ),
                    )
                )
                conversationDao.markMessage(entity.conversationId, entity.sentAt)
            }
        }
        return inserted
    }

    companion object {
        const val SOURCE = "dingtalk"
        private const val HISTORY_PAGE_SIZE = 50
        private const val MAX_PAGES = 20
        private const val UPLOAD_BATCH = 50
    }
}
