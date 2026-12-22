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
import com.mindflow.app.data.remote.ApiErrors
import com.mindflow.app.data.remote.MindFlowApis
import com.mindflow.app.data.remote.dto.AuthorizationActionRequest
import com.mindflow.app.data.remote.dto.AuthorizationUpdateRequest
import com.mindflow.app.data.remote.dto.ConversationAuthorizationDto
import com.mindflow.app.data.remote.dto.ConversationSyncItem
import com.mindflow.app.data.remote.dto.ConversationSyncRequest
import com.mindflow.app.data.remote.dto.MessageIngestItem
import com.mindflow.app.data.remote.dto.MessageIngestRequest
import com.mindflow.app.data.remote.dto.MessageInsightDto
import com.mindflow.app.data.remote.dto.MessageSyncRequest
import com.mindflow.app.util.DwsAuthorizationFormat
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
    val syncingConversationId: String? = null,
    val realtimeActive: Boolean = false,
    val lastComplete: Boolean? = null,
    val lastStopReason: String? = null,
    val lastError: String? = null,
    val lastSyncedConversation: String? = null,
    val pagesFetched: Int = 0,
    val messagesReceived: Int = 0,
    val authBusy: Boolean = false,
    val authMessage: String? = null,
    val authError: String? = null,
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
    val blockedUploads: Flow<Int> = outboxDao.observeBlockedCount()

    private var realtimeJob: Job? = null
    private var lastRemoteConversationIds: Set<String> = emptySet()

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
        lastRemoteConversationIds = remote.map { it.id }.toSet()
        val existing = conversationDao.all().associateBy { it.id }
        conversationDao.upsertAll(
            remote.map { item ->
                val previous = existing[item.id]
                DwsConversationEntity(
                    id = item.id,
                    name = item.name,
                    type = item.type,
                    enabled = previous?.collectionEnabled ?: false,
                    lastSyncAt = previous?.lastSyncAt,
                    lastMessageAt = previous?.lastMessageAt ?: item.lastMessageAt,
                    unreadCount = previous?.unreadCount ?: item.unreadCount,
                    authorizationId = previous?.authorizationId,
                    authStatus = previous?.authStatus ?: DwsAuthorizationFormat.UNAUTHORIZED,
                    isAvailable = true,
                    collectionEnabled = previous?.collectionEnabled ?: false,
                    uploadEnabled = previous?.uploadEnabled ?: false,
                    aiAnalysisEnabled = previous?.aiAnalysisEnabled ?: false,
                    lastSyncStatus = previous?.lastSyncStatus ?: "never",
                    lastSyncError = previous?.lastSyncError,
                )
            }
        )
        if (!gateway.isMock) {
            syncConversationsToBackend()
        }
    }

    suspend fun syncConversationsToBackend(): Boolean {
        val apis = api ?: return false
        if (gateway.isMock) return false
        val local = conversationDao.all()
        if (local.isEmpty()) return false
        return try {
            val response = apis.messages.syncConversationAuthorizations(
                ConversationSyncRequest(
                    source = SOURCE,
                    conversations = local.map {
                        ConversationSyncItem(
                            conversation_id = it.id,
                            name = it.name,
                            type = it.type,
                            available = lastRemoteConversationIds.isEmpty() || it.id in lastRemoteConversationIds,
                        )
                    },
                    complete = true,
                )
            )
            response.authorizations.forEach { applyAuthorizationDto(it) }
            _state.update { it.copy(authError = null) }
            true
        } catch (exc: CancellationException) {
            throw exc
        } catch (exc: Exception) {
            _state.update { it.copy(authError = ApiErrors.message(exc)) }
            false
        }
    }

    private suspend fun applyAuthorizationDto(dto: ConversationAuthorizationDto) {
        val existing = conversationDao.get(dto.conversation_id)
        if (existing == null) {
            conversationDao.upsertAll(
                listOf(
                    DwsConversationEntity(
                        id = dto.conversation_id,
                        name = dto.conversation_name,
                        type = dto.conversation_type,
                        enabled = false,
                        authorizationId = dto.id,
                        authStatus = dto.authorization_status,
                        isAvailable = dto.is_available,
                        collectionEnabled = dto.collection_enabled,
                        uploadEnabled = dto.upload_enabled,
                        aiAnalysisEnabled = dto.ai_analysis_enabled,
                        lastSyncStatus = "never",
                    )
                )
            )
        } else {
            conversationDao.updateAuthorization(
                id = dto.conversation_id,
                authorizationId = dto.id,
                authStatus = dto.authorization_status,
                isAvailable = dto.is_available,
                collection = dto.collection_enabled,
                upload = dto.upload_enabled,
                ai = dto.ai_analysis_enabled,
                name = dto.conversation_name.ifBlank { existing.name },
                type = dto.conversation_type.ifBlank { existing.type },
            )
        }
        val updated = conversationDao.get(dto.conversation_id)?.let(DwsMapper::conversation) ?: return
        if (DwsAuthorizationFormat.canUpload(updated)) {
            unblockConversationOutbox(dto.conversation_id)
            backfillLocalMessages(dto.conversation_id)
        } else {
            blockConversationOutbox(dto.conversation_id, blockReason(updated))
        }
    }

    private suspend fun requireAuthorizationId(conversationId: String): Long? {
        val local = conversationDao.get(conversationId) ?: return null
        if (local.authorizationId != null) return local.authorizationId
        syncConversationsToBackend()
        return conversationDao.get(conversationId)?.authorizationId
    }

    private suspend fun performAuthorizationAction(
        conversationId: String,
        successMessage: String,
        action: suspend (MindFlowApis, Long) -> ConversationAuthorizationDto,
    ): Boolean {
        if (_state.value.authBusy) return false
        val apis = api
        if (apis == null) {
            _state.update { it.copy(authError = "未连接后端，无法修改授权") }
            return false
        }
        _state.update { it.copy(authBusy = true, authError = null, authMessage = null) }
        return try {
            val authId = requireAuthorizationId(conversationId)
            if (authId == null) {
                _state.update { it.copy(authError = "无法同步会话授权信息，请重试") }
                false
            } else {
                val dto = action(apis, authId)
                applyAuthorizationDto(dto)
                _state.update { it.copy(authMessage = successMessage, authError = null) }
                if (realtimeJob?.isActive == true) {
                    restartRealtimeIfActive()
                }
                true
            }
        } catch (exc: CancellationException) {
            throw exc
        } catch (exc: Exception) {
            _state.update { it.copy(authError = ApiErrors.message(exc)) }
            false
        } finally {
            _state.update { it.copy(authBusy = false) }
        }
    }

    suspend fun grantConversation(
        conversationId: String,
        upload: Boolean = false,
        ai: Boolean = false,
        reason: String = "",
    ): Boolean = performAuthorizationAction(
        conversationId,
        "已授权该会话（采集已开启；上传=" + (if (upload) "开" else "关") +
            "，AI=" + (if (ai) "开" else "关") + "）",
    ) { apis, authId ->
        apis.messages.grantConversationAuthorization(
            authId,
            AuthorizationActionRequest(
                collection_enabled = true,
                upload_enabled = upload,
                ai_analysis_enabled = ai,
                reason = reason.trim().takeIf { it.isNotEmpty() },
            ),
        )
    }

    suspend fun updateConversationPermissions(
        conversationId: String,
        collection: Boolean,
        upload: Boolean,
        ai: Boolean,
        reason: String = "",
    ): Boolean = performAuthorizationAction(conversationId, "会话权限已更新") { apis, authId ->
        apis.messages.updateConversationAuthorization(
            authId,
            AuthorizationUpdateRequest(
                collection_enabled = collection,
                upload_enabled = upload,
                ai_analysis_enabled = ai,
                reason = reason.trim().takeIf { it.isNotEmpty() },
            ),
        )
    }

    suspend fun pauseConversation(conversationId: String, reason: String = ""): Boolean =
        performAuthorizationAction(conversationId, "会话已暂停") { apis, authId ->
            apis.messages.pauseConversationAuthorization(
                authId,
                AuthorizationActionRequest(reason = reason.trim().takeIf { it.isNotEmpty() }),
            )
        }

    suspend fun resumeConversation(conversationId: String, reason: String = ""): Boolean =
        performAuthorizationAction(conversationId, "会话已恢复") { apis, authId ->
            apis.messages.resumeConversationAuthorization(
                authId,
                AuthorizationActionRequest(reason = reason.trim().takeIf { it.isNotEmpty() }),
            )
        }

    suspend fun revokeConversation(conversationId: String, reason: String = ""): Boolean =
        performAuthorizationAction(conversationId, "会话授权已撤销") { apis, authId ->
            apis.messages.revokeConversationAuthorization(
                authId,
                AuthorizationActionRequest(reason = reason.trim().takeIf { it.isNotEmpty() }),
            )
        }

    fun clearAuthMessage() {
        _state.update { it.copy(authMessage = null, authError = null) }
    }

    suspend fun setConversationEnabled(conversationId: String, enabled: Boolean) {
        conversationDao.setEnabled(conversationId, enabled)
    }

    suspend fun syncHistory(conversationId: String): DwsSyncOutcome {
        if (_state.value.syncing) return DwsSyncOutcome(stopReason = "already_running")
        val model = conversationDao.get(conversationId)?.let(DwsMapper::conversation)
        if (model == null || !DwsAuthorizationFormat.canCollect(model)) {
            val reason = when {
                model == null -> "not_found"
                !model.isAvailable -> "unavailable"
                model.authStatus == DwsAuthorizationFormat.UNAUTHORIZED -> "not_authorized"
                model.authStatus == DwsAuthorizationFormat.PAUSED -> "paused"
                model.authStatus == DwsAuthorizationFormat.REVOKED -> "revoked"
                !model.collectionEnabled -> "collection_disabled"
                else -> "permission_denied"
            }
            _state.update {
                it.copy(
                    lastError = "会话未授权采集或已暂停/撤销：" + reason,
                    lastComplete = false,
                    lastStopReason = reason,
                )
            }
            return DwsSyncOutcome(stopReason = reason, failures = listOf(reason))
        }
        _state.update {
            it.copy(
                syncing = true,
                syncingConversationId = conversationId,
                lastError = null,
                lastSyncedConversation = conversationId,
                pagesFetched = 0,
                messagesReceived = 0,
            )
        }
        conversationDao.setSyncState(conversationId, "syncing", null)

        var cursor = cursorDao.get(SOURCE, conversationId)?.cursor
        var fetched = 0
        var created = 0
        var pages = 0
        var complete = false
        var stopReason: String? = null
        val failures = mutableListOf<String>()

        try {
            do {
                val current = conversationDao.get(conversationId)?.let(DwsMapper::conversation)
                if (current == null || !DwsAuthorizationFormat.canCollect(current)) {
                    stopReason = "permission_changed"
                    failures.add("permission_changed")
                    break
                }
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

            val syncStatus = when {
                failures.isNotEmpty() -> "partial"
                complete -> "succeeded"
                else -> "partial"
            }
            val syncError = failures.firstOrNull()
            conversationDao.setSyncState(conversationId, syncStatus, syncError)
            _state.update {
                it.copy(
                    syncing = false,
                    syncingConversationId = null,
                    lastComplete = complete && failures.isEmpty(),
                    lastStopReason = stopReason,
                    lastError = failures.firstOrNull(),
                    messagesReceived = fetched,
                    pagesFetched = pages,
                )
            }
            reportSync(
                conversationId = conversationId,
                status = syncStatus,
                fetched = fetched,
                created = created,
                complete = complete,
                errorMessage = syncError,
            )
            uploadPending()
            return DwsSyncOutcome(fetched, created, complete, stopReason, failures)
        } catch (exc: CancellationException) {
            conversationDao.setSyncState(conversationId, "failed", "同步已取消")
            _state.update {
                it.copy(syncing = false, syncingConversationId = null, lastError = "同步已取消")
            }
            throw exc
        } catch (exc: Exception) {
            val message = exc.message ?: "历史同步失败"
            conversationDao.setSyncState(conversationId, "failed", message)
            _state.update {
                it.copy(
                    syncing = false,
                    syncingConversationId = null,
                    lastComplete = false,
                    lastError = message,
                )
            }
            reportSync(
                conversationId = conversationId,
                status = "failed",
                fetched = fetched,
                created = created,
                complete = false,
                errorMessage = message,
            )
            return DwsSyncOutcome(fetched, created, false, "failed", listOfNotNull(exc.message))
        }
    }

    suspend fun startRealtime() {
        if (realtimeJob?.isActive == true) return
        val ids = conversationDao.enabled().map { it.id }.toSet()
        if (ids.isEmpty()) {
            _state.update { it.copy(lastError = "没有已授权采集的会话") }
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

    private suspend fun restartRealtimeIfActive() {
        stopRealtime()
        startRealtime()
    }

    suspend fun uploadPending(): Int {
        if (gateway.isMock) return 0
        val apis = api ?: return 0
        val rows = outboxDao.pending(UPLOAD_BATCH)
        if (rows.isEmpty()) return 0
        var uploaded = 0
        var refreshAuthorizationNeeded = false
        rows.groupBy { it.source }.forEach { (source, batch) ->
            val decoded = batch.mapNotNull { row ->
                val item = runCatching {
                    json.decodeFromString(MessageIngestItem.serializer(), row.payloadJson)
                }.getOrNull() ?: return@mapNotNull null
                row to item
            }
            if (decoded.isEmpty()) return@forEach
            // Re-check permission immediately before sending; revocations can happen
            // between enqueue, WorkManager scheduling and retry.
            val permitted = mutableListOf<Pair<DwsOutboxEntity, MessageIngestItem>>()
            for ((row, item) in decoded) {
                val convId = item.conversation_id?.takeIf { it.isNotBlank() }
                    ?: row.conversationId
                val conv = conversationDao.get(convId)?.let(DwsMapper::conversation)
                if (conv == null || !DwsAuthorizationFormat.canUpload(conv)) {
                    outboxDao.block(row.id, blockReason(conv))
                    messageDao.markSyncStatus(row.source, row.externalId, "blocked")
                } else {
                    permitted.add(row to item)
                }
            }
            if (permitted.isEmpty()) return@forEach
            val items = permitted.map { it.second }
            try {
                val response = apis.messages.ingest(MessageIngestRequest(source, items))
                val byClient = permitted.mapNotNull { (row, item) ->
                    item.client_message_id?.let { it to row }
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
                            if (result.error_code == "CONVERSATION_UNAUTHORIZED") {
                                outboxDao.block(row.id, "permission_denied")
                                messageDao.markSyncStatus(row.source, row.externalId, "blocked")
                                refreshAuthorizationNeeded = true
                            } else {
                                outboxDao.mark(
                                    row.id,
                                    "failed",
                                    result.error_code ?: "rejected",
                                )
                                messageDao.markSyncStatus(row.source, row.externalId, "failed")
                            }
                        }
                    }
                }
            } catch (exc: CancellationException) {
                throw exc
            } catch (exc: Exception) {
                permitted.forEach { (row, _) ->
                    outboxDao.retry(row.id, exc.message ?: "upload_failed")
                }
            }
        }
        if (uploaded > 0) outboxDao.clearUploaded()
        if (refreshAuthorizationNeeded) {
            runCatching { syncConversationsToBackend() }
        }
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

    private fun parseItemConversationId(row: DwsOutboxEntity): String {
        if (row.conversationId.isNotBlank()) return row.conversationId
        return runCatching {
            json.decodeFromString(MessageIngestItem.serializer(), row.payloadJson)
                .conversation_id
                ?.takeIf { it.isNotBlank() }
        }.getOrNull() ?: ""
    }

    private fun blockReason(conversation: DwsConversation?): String = when {
        conversation == null -> "permission_unauthorized"
        !conversation.isAvailable -> "permission_unavailable"
        conversation.authStatus == DwsAuthorizationFormat.UNAUTHORIZED -> "permission_unauthorized"
        conversation.authStatus == DwsAuthorizationFormat.PAUSED -> "permission_paused"
        conversation.authStatus == DwsAuthorizationFormat.REVOKED -> "permission_revoked"
        conversation.authStatus != DwsAuthorizationFormat.AUTHORIZED -> "permission_denied"
        !conversation.collectionEnabled -> "permission_collection_disabled"
        !conversation.uploadEnabled -> "permission_upload_disabled"
        else -> "permission_denied"
    }

    private suspend fun blockConversationOutbox(conversationId: String, reason: String) {
        val rows = outboxDao.allUnsent().filter { parseItemConversationId(it) == conversationId }
        rows.forEach { row ->
            outboxDao.block(row.id, reason)
            messageDao.markSyncStatus(row.source, row.externalId, "blocked")
        }
    }

    private suspend fun unblockConversationOutbox(conversationId: String) {
        val rows = outboxDao.allBlocked().filter {
            parseItemConversationId(it) == conversationId &&
                (it.lastError ?: "").startsWith("permission_")
        }
        if (rows.isNotEmpty()) {
            outboxDao.unblock(rows.map { it.id })
            rows.forEach { messageDao.markSyncStatus(it.source, it.externalId, "local") }
        }
    }

    private suspend fun backfillLocalMessages(conversationId: String) {
        val localMessages = messageDao.localOnlyForConversation(conversationId)
        localMessages.forEach { entity ->
            outboxDao.enqueue(
                DwsOutboxEntity(
                    source = SOURCE,
                    externalId = entity.externalId,
                    conversationId = entity.conversationId,
                    payloadJson = json.encodeToString(
                        MessageIngestItem.serializer(),
                        DwsMapper.ingestItem(entity),
                    ),
                )
            )
        }
    }

    private suspend fun persistPage(conversationId: String, page: DwsHistoryPage): Int {
        val conversation = conversationDao.get(conversationId)?.let(DwsMapper::conversation)
        if (conversation == null || !DwsAuthorizationFormat.canCollect(conversation)) {
            return 0
        }
        val canUpload = DwsAuthorizationFormat.canUpload(conversation)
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
            if (canUpload) {
                newRows.forEach { entity ->
                    outboxDao.enqueue(
                        DwsOutboxEntity(
                            source = SOURCE,
                            externalId = entity.externalId,
                            conversationId = entity.conversationId,
                            payloadJson = json.encodeToString(
                                MessageIngestItem.serializer(),
                                DwsMapper.ingestItem(entity),
                            ),
                        )
                    )
                }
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
        val conversation = conversationDao.get(message.conversationId)?.let(DwsMapper::conversation)
        if (conversation == null || !DwsAuthorizationFormat.canCollect(conversation)) {
            return false
        }
        val canUpload = DwsAuthorizationFormat.canUpload(conversation)
        var inserted = false
        database.withTransaction {
            val entity = DwsMapper.entity(message)
            val rowId = messageDao.insertAll(listOf(entity)).firstOrNull()
            if (rowId != null && rowId != -1L) {
                inserted = true
                if (canUpload) {
                    outboxDao.enqueue(
                        DwsOutboxEntity(
                            source = SOURCE,
                            externalId = entity.externalId,
                            conversationId = entity.conversationId,
                            payloadJson = json.encodeToString(
                                MessageIngestItem.serializer(),
                                DwsMapper.ingestItem(entity),
                            ),
                        )
                    )
                }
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
