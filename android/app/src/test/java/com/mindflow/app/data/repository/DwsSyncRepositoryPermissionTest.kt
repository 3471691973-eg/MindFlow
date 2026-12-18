package com.mindflow.app.data.repository

import android.app.Application
import androidx.room.Room
import androidx.test.core.app.ApplicationProvider
import com.mindflow.app.data.dws.DwsConversation
import com.mindflow.app.data.dws.DwsGateway
import com.mindflow.app.data.dws.DwsHistoryPage
import com.mindflow.app.data.dws.DwsMessage
import com.mindflow.app.data.dws.DwsStatus
import com.mindflow.app.data.local.MindFlowDatabase
import com.mindflow.app.data.remote.AiApi
import com.mindflow.app.data.remote.AuthApi
import com.mindflow.app.data.remote.IntelligenceApi
import com.mindflow.app.data.remote.MemoryApi
import com.mindflow.app.data.remote.MessageApi
import com.mindflow.app.data.remote.MindFlowApis
import com.mindflow.app.data.remote.TokenStore
import com.mindflow.app.data.remote.dto.AuthorizationActionRequest
import com.mindflow.app.data.remote.dto.AuthorizationUpdateRequest
import com.mindflow.app.data.remote.dto.ConversationAuthorizationDto
import com.mindflow.app.data.remote.dto.ConversationAuthorizationEventDto
import com.mindflow.app.data.remote.dto.ConversationSyncRequest
import com.mindflow.app.data.remote.dto.ConversationSyncResponse
import com.mindflow.app.data.remote.dto.InsightConfirmResponse
import com.mindflow.app.data.remote.dto.MessageIngestRequest
import com.mindflow.app.data.remote.dto.MessageIngestResponse
import com.mindflow.app.data.remote.dto.MessageIngestResult
import com.mindflow.app.data.remote.dto.MessageInsightDto
import com.mindflow.app.data.remote.dto.MessageSyncRecordDto
import com.mindflow.app.data.remote.dto.MessageSyncRequest
import com.mindflow.app.data.remote.dto.Page
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.emptyFlow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withTimeout
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import java.lang.reflect.Proxy
import java.util.concurrent.CopyOnWriteArrayList
import java.util.concurrent.atomic.AtomicInteger

/**
 * G3 Android repository permission-boundary tests (Room in-memory + fake DWS
 * gateway + fake backend API). Tag: UNIT_TESTED / MOCK_API_TESTED — no real
 * DWS, backend or DeepSeek calls.
 */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34], application = Application::class)
class DwsSyncRepositoryPermissionTest {

    private class FakeGateway : DwsGateway {
        override val isMock: Boolean = false
        var conversations: List<DwsConversation> = listOf(
            DwsConversation("cid-1", "测试群", "group", isAvailable = true)
        )
        var pageMessages: List<DwsMessage> = listOf(
            DwsMessage(
                externalId = "dws:m1",
                conversationId = "cid-1",
                conversationType = "group",
                conversationName = "测试群",
                senderName = "张三",
                content = "合成测试消息",
                sentAt = 1_766_000_000_000L,
            )
        )
        var historyCalls = 0
        var subscribeCalls = 0

        override suspend fun status(): DwsStatus = DwsStatus(
            connected = true,
            account = com.mindflow.app.data.dws.DwsAccount("测试账号", "connected"),
            backend = "native",
            isMock = false,
            version = "test",
        )

        override suspend fun listConversations(): List<DwsConversation> = conversations

        override suspend fun syncHistory(
            conversationId: String,
            cursor: String?,
            limit: Int,
        ): DwsHistoryPage {
            historyCalls += 1
            return DwsHistoryPage(
                messages = pageMessages,
                complete = true,
                hasMore = false,
                stopReason = "complete",
            )
        }

        override fun subscribe(conversationIds: Set<String>): Flow<DwsMessage> {
            subscribeCalls += 1
            return emptyFlow()
        }

        override suspend fun close() = Unit
    }

    private class FakeMessageApi : MessageApi {
        val auths = linkedMapOf<String, ConversationAuthorizationDto>()
        val ingestCalls = AtomicInteger(0)
        val syncCalls = AtomicInteger(0)
        var nextId = 1L
        var ingestHandler: (MessageIngestRequest) -> MessageIngestResponse = { request ->
            MessageIngestResponse(
                accepted = request.items.size,
                results = request.items.map {
                    MessageIngestResult(
                        client_message_id = it.client_message_id,
                        id = 1,
                        status = "created",
                    )
                },
            )
        }
        var failIngestWith: Exception? = null
        var failSyncWith: Exception? = null

        private fun recompute(dto: ConversationAuthorizationDto): ConversationAuthorizationDto {
            val effectiveCollection =
                dto.is_available && dto.status == "authorized" && dto.collection_enabled
            val effectiveUpload = effectiveCollection && dto.upload_enabled
            val effectiveAi = effectiveUpload && dto.ai_analysis_enabled
            return dto.copy(
                effective_collection = effectiveCollection,
                effective_upload = effectiveUpload,
                effective_ai_analysis = effectiveAi,
            )
        }

        fun setServerState(
            conversationId: String,
            status: String,
            available: Boolean = true,
            collection: Boolean = true,
            upload: Boolean = false,
            ai: Boolean = false,
        ) {
            val prev = auths[conversationId]
                ?: ConversationAuthorizationDto(
                    id = nextId++,
                    conversation_id = conversationId,
                    conversation_name = "测试群",
                    conversation_type = "group",
                )
            auths[conversationId] = recompute(
                prev.copy(
                    status = status,
                    authorization_status = status,
                    is_available = available,
                    collection_enabled = collection,
                    upload_enabled = upload,
                    ai_analysis_enabled = ai,
                )
            )
        }

        private fun find(id: Long): ConversationAuthorizationDto =
            auths.values.firstOrNull { it.id == id } ?: error("missing auth $id")

        private fun replace(updated: ConversationAuthorizationDto): ConversationAuthorizationDto {
            val next = recompute(updated)
            auths[next.conversation_id] = next
            return next
        }

        override suspend fun syncConversationAuthorizations(
            body: ConversationSyncRequest,
        ): ConversationSyncResponse {
            syncCalls.incrementAndGet()
            failSyncWith?.let { throw it }
            body.conversations.forEach { item ->
                val prev = auths[item.conversation_id]
                if (prev == null) {
                    auths[item.conversation_id] = recompute(
                        ConversationAuthorizationDto(
                            id = nextId++,
                            conversation_id = item.conversation_id,
                            conversation_name = item.name,
                            conversation_type = item.type,
                            is_available = item.available,
                            status = "unauthorized",
                            authorization_status = "unauthorized",
                        )
                    )
                } else {
                    auths[item.conversation_id] = recompute(
                        prev.copy(
                            conversation_name = item.name.ifBlank { prev.conversation_name },
                            conversation_type = item.type.ifBlank { prev.conversation_type },
                            is_available = item.available,
                        )
                    )
                }
            }
            return ConversationSyncResponse(
                synced = body.conversations.size,
                authorizations = body.conversations.mapNotNull { auths[it.conversation_id] },
            )
        }

        override suspend fun updateConversationAuthorization(
            id: Long,
            body: AuthorizationUpdateRequest,
        ): ConversationAuthorizationDto {
            val prev = find(id)
            val collection = body.collection_enabled ?: prev.collection_enabled
            val upload = body.upload_enabled ?: prev.upload_enabled
            val ai = body.ai_analysis_enabled ?: prev.ai_analysis_enabled
            return replace(prev.copy(collection_enabled = collection, upload_enabled = upload, ai_analysis_enabled = ai))
        }

        override suspend fun grantConversationAuthorization(
            id: Long,
            body: AuthorizationActionRequest,
        ): ConversationAuthorizationDto {
            val prev = find(id)
            return replace(
                prev.copy(
                    status = "authorized",
                    authorization_status = "authorized",
                    collection_enabled = body.collection_enabled ?: true,
                    upload_enabled = body.upload_enabled ?: false,
                    ai_analysis_enabled = body.ai_analysis_enabled ?: false,
                )
            )
        }

        override suspend fun pauseConversationAuthorization(
            id: Long,
            body: AuthorizationActionRequest,
        ): ConversationAuthorizationDto = replace(
            find(id).copy(status = "paused", authorization_status = "paused")
        )

        override suspend fun resumeConversationAuthorization(
            id: Long,
            body: AuthorizationActionRequest,
        ): ConversationAuthorizationDto = replace(
            find(id).copy(status = "authorized", authorization_status = "authorized")
        )

        override suspend fun revokeConversationAuthorization(
            id: Long,
            body: AuthorizationActionRequest,
        ): ConversationAuthorizationDto = replace(
            find(id).copy(
                status = "revoked",
                authorization_status = "revoked",
                collection_enabled = false,
                upload_enabled = false,
                ai_analysis_enabled = false,
            )
        )

        override suspend fun ingest(body: MessageIngestRequest): MessageIngestResponse {
            ingestCalls.incrementAndGet()
            failIngestWith?.let { throw it }
            return ingestHandler(body)
        }

        override suspend fun list(
            source: String?,
            conversationId: String?,
            pageSize: Int,
        ): Page<com.mindflow.app.data.remote.dto.ExternalMessageDto> = Page()

        override suspend fun reportSync(body: MessageSyncRequest): MessageSyncRecordDto =
            MessageSyncRecordDto(id = 1)

        override suspend fun insights(
            status: String?,
            pageSize: Int,
        ): Page<MessageInsightDto> = Page()

        override suspend fun confirmInsight(id: Long): InsightConfirmResponse =
            InsightConfirmResponse(insight = MessageInsightDto(id = id, status = "confirmed"))

        override suspend fun ignoreInsight(id: Long): MessageInsightDto =
            MessageInsightDto(id = id, status = "ignored")

        override suspend fun conversationAuthorizations(
            source: String?,
            status: String?,
            pageSize: Int,
        ): Page<ConversationAuthorizationDto> = Page(0, null, null, auths.values.toList())

        override suspend fun conversationAuthorizationEvents(
            conversationId: String?,
            pageSize: Int,
        ): Page<ConversationAuthorizationEventDto> = Page()
    }

    private fun unusedApi(clazz: Class<*>): Any =
        Proxy.newProxyInstance(clazz.classLoader, arrayOf(clazz)) { proxy, method, _ ->
            when (method.name) {
                "toString" -> "unused:${clazz.simpleName}"
                "hashCode" -> System.identityHashCode(proxy)
                "equals" -> false
                else -> error("unused api method ${clazz.simpleName}.${method.name}")
            }
        }

    private fun apis(messageApi: FakeMessageApi): MindFlowApis {
        val context = ApplicationProvider.getApplicationContext<Application>()
        return MindFlowApis(
            auth = unusedApi(AuthApi::class.java) as AuthApi,
            ai = unusedApi(AiApi::class.java) as AiApi,
            memory = unusedApi(MemoryApi::class.java) as MemoryApi,
            messages = messageApi,
            intelligence = unusedApi(IntelligenceApi::class.java) as IntelligenceApi,
            tokenStore = TokenStore(context),
        )
    }

    private fun newDatabase(): MindFlowDatabase =
        Room.inMemoryDatabaseBuilder(
            ApplicationProvider.getApplicationContext<Application>(),
            MindFlowDatabase::class.java,
        ).allowMainThreadQueries().build()

    private fun awaitUntil(timeoutMs: Long = 5_000, condition: suspend () -> Boolean) = runBlocking {
        withTimeout(timeoutMs) {
            while (!condition()) delay(20)
        }
    }

    private fun awaitInitialLoad(
        db: MindFlowDatabase,
        repo: DwsSyncRepository,
        api: FakeMessageApi,
    ) {
        awaitUntil {
            db.dwsConversationDao().get("cid-1") != null && api.syncCalls.get() >= 1
        }
        // Ensure initial load finished before tests mutate state.
        awaitUntil { !repo.state.value.authBusy }
    }

    private fun runRepo(
        gateway: FakeGateway = FakeGateway(),
        api: FakeMessageApi = FakeMessageApi(),
        db: MindFlowDatabase = newDatabase(),
        block: suspend (DwsSyncRepository, MindFlowDatabase, FakeGateway, FakeMessageApi) -> Unit,
    ) = runBlocking {
        val repo = DwsSyncRepository(db, apis(api), gateway)
        try {
            awaitInitialLoad(db, repo, api)
            block(repo, db, gateway, api)
        } finally {
            repo.close()
            db.close()
        }
    }

    @Test
    fun `authorization sync defaults unauthorized and permission updates update room`() = runRepo { repo, db, _, _ ->
        val local = db.dwsConversationDao().get("cid-1")!!
        assertEquals("unauthorized", local.authStatus)
        assertFalse(local.collectionEnabled)
        assertFalse(local.uploadEnabled)
        assertFalse(local.aiAnalysisEnabled)

        val updated = repo.grantConversation(
            "cid-1", upload = true, ai = false, reason = "test"
        )
        assertTrue(updated)
        val row = db.dwsConversationDao().get("cid-1")!!
        assertEquals("authorized", row.authStatus)
        assertTrue(row.collectionEnabled)
        assertTrue(row.uploadEnabled)
        assertFalse(row.aiAnalysisEnabled)
        assertEquals(null, repo.state.value.authError)
    }

    @Test
    fun `collection without upload keeps messages local and grant backfills outbox`() = runRepo { repo, db, gateway, api ->
        assertTrue(repo.grantConversation("cid-1", upload = false, ai = false))
        val outcome = repo.syncHistory("cid-1")
        assertEquals(1, outcome.fetched)
        assertEquals(1, outcome.created)
        assertEquals(1, gateway.historyCalls)
        assertEquals(0, db.dwsOutboxDao().pending().size)
        val message = db.dwsMessageDao().localOnlyForConversation("cid-1").single()
        assertEquals("cid-1", message.conversationId)
        assertEquals(0, api.ingestCalls.get())

        assertTrue(
            repo.grantConversation("cid-1", upload = true, ai = false)
        )
        val pending = db.dwsOutboxDao().pending()
        assertEquals(1, pending.size)
        assertEquals("cid-1", pending.single().conversationId)
        assertEquals(1, repo.uploadPending())
        assertEquals(1, api.ingestCalls.get())
        assertTrue(db.dwsOutboxDao().allUnsent().isEmpty())
    }

    @Test
    fun `revoking upload blocks queued outbox and never calls ingest`() = runRepo { repo, db, _, api ->
        repo.grantConversation("cid-1", upload = true, ai = false)
        api.failIngestWith = RuntimeException("offline during sync")
        repo.syncHistory("cid-1")
        assertEquals(1, db.dwsOutboxDao().pending().size)
        assertEquals(1, api.ingestCalls.get())

        repo.updateConversationPermissions("cid-1", collection = true, upload = false, ai = false)
        assertEquals(1, db.dwsOutboxDao().allBlocked().size)
        assertEquals("permission_upload_disabled", db.dwsOutboxDao().allBlocked().single().lastError)
        api.failIngestWith = null
        assertEquals(0, repo.uploadPending())
        assertEquals(1, api.ingestCalls.get())
        assertTrue(db.dwsOutboxDao().pending().isEmpty())
    }

    @Test
    fun `retry after network failure rechecks permission and blocks without second request`() = runRepo { repo, db, _, api ->
        repo.grantConversation("cid-1", upload = true, ai = false)
        api.failIngestWith = RuntimeException("network down")
        repo.syncHistory("cid-1")
        assertEquals(1, api.ingestCalls.get())
        assertEquals(1, db.dwsOutboxDao().pending().size)

        // Simulate the server-side/local mirror revocation while WorkManager retry is pending.
        db.dwsConversationDao().updateAuthorization(
            id = "cid-1",
            authorizationId = db.dwsConversationDao().get("cid-1")!!.authorizationId,
            authStatus = "revoked",
            isAvailable = true,
            collection = false,
            upload = false,
            ai = false,
            name = "测试群",
            type = "group",
        )
        assertEquals(0, repo.uploadPending())
        assertEquals(1, api.ingestCalls.get())
        assertEquals(1, db.dwsOutboxDao().allBlocked().size)
        assertTrue(db.dwsOutboxDao().pending().isEmpty())
    }

    @Test
    fun `server unauthorized rejection blocks outbox and blocks future retries`() = runRepo { repo, db, _, api ->
        repo.grantConversation("cid-1", upload = true, ai = false)
        val syncBefore = api.syncCalls.get()
        api.ingestHandler = { request ->
            MessageIngestResponse(
                rejected = request.items.size,
                results = request.items.map {
                    MessageIngestResult(
                        client_message_id = it.client_message_id,
                        status = "rejected",
                        error_code = "CONVERSATION_UNAUTHORIZED",
                    )
                },
            )
        }
        api.setServerState("cid-1", "revoked", collection = false, upload = false, ai = false)
        repo.syncHistory("cid-1")
        assertEquals(0, repo.uploadPending())
        assertEquals(1, api.ingestCalls.get())
        assertEquals(1, db.dwsOutboxDao().allBlocked().size)
        assertTrue(api.syncCalls.get() > syncBefore)
        assertEquals(0, repo.uploadPending())
        assertEquals(1, api.ingestCalls.get())
    }

    @Test
    fun `pause and revoke block history sync and revoke blocks upload`() = runRepo { repo, db, gateway, api ->
        repo.grantConversation("cid-1", upload = true, ai = false)
        assertTrue(repo.pauseConversation("cid-1", "暂停"))
        val paused = repo.syncHistory("cid-1")
        assertEquals("paused", paused.stopReason)
        assertEquals(0, gateway.historyCalls)
        assertEquals(0, api.ingestCalls.get())

        assertTrue(repo.resumeConversation("cid-1", "恢复"))
        api.failIngestWith = RuntimeException("offline after resume")
        val resumed = repo.syncHistory("cid-1")
        assertEquals(1, resumed.created)
        assertEquals(1, gateway.historyCalls)
        assertEquals(1, api.ingestCalls.get())

        assertTrue(repo.revokeConversation("cid-1", "撤销"))
        assertEquals(1, db.dwsOutboxDao().allBlocked().size)
        val revoked = repo.syncHistory("cid-1")
        assertEquals("revoked", revoked.stopReason)
        assertEquals(1, gateway.historyCalls)
        api.failIngestWith = null
        assertEquals(0, repo.uploadPending())
        assertEquals(1, api.ingestCalls.get())
        // Revocation keeps already-collected local messages (not deletion).
        assertEquals(1, db.dwsMessageDao().countForConversation("cid-1"))
    }

    @Test
    fun `restart preserves local auth then server-refresh blocks stale outbox`() = runBlocking {
        val db = newDatabase()
        val gateway = FakeGateway()
        val api = FakeMessageApi()
        val first = DwsSyncRepository(db, apis(api), gateway)
        try {
            awaitInitialLoad(db, first, api)
            first.grantConversation("cid-1", upload = true, ai = false)
            api.failIngestWith = RuntimeException("offline before restart")
            first.syncHistory("cid-1")
            assertEquals(1, api.ingestCalls.get())
            assertEquals(1, db.dwsOutboxDao().pending().size)
            assertEquals("authorized", db.dwsConversationDao().get("cid-1")!!.authStatus)
            first.close()
        } finally {
            first.close()
        }

        // Server was revoked while the app was stopped; new process re-syncs on startup.
        api.setServerState("cid-1", "revoked", collection = false, upload = false, ai = false)
        api.failIngestWith = null
        val second = DwsSyncRepository(db, apis(api), gateway)
        try {
            awaitUntil { second.state.value.authError == null && api.syncCalls.get() >= 2 }
            awaitUntil { db.dwsConversationDao().get("cid-1")!!.authStatus == "revoked" }
            val uploads = second.uploadPending()
            assertEquals(0, uploads)
            assertEquals(1, api.ingestCalls.get())
            assertEquals(1, db.dwsOutboxDao().allBlocked().size)
        } finally {
            second.close()
            db.close()
        }
    }
}
