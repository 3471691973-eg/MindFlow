package com.mindflow.app.data.local

import androidx.room.Dao
import androidx.room.Insert
import androidx.room.OnConflictStrategy
import androidx.room.Query
import androidx.room.Upsert
import kotlinx.coroutines.flow.Flow

@Dao
interface DwsConversationDao {

    @Query("SELECT * FROM dws_conversations ORDER BY name")
    fun observeAll(): Flow<List<DwsConversationEntity>>

    @Query("SELECT * FROM dws_conversations ORDER BY name")
    suspend fun all(): List<DwsConversationEntity>

    @Query(
        "SELECT * FROM dws_conversations WHERE authStatus = 'authorized' " +
            "AND isAvailable = 1 AND collectionEnabled = 1 ORDER BY name"
    )
    suspend fun enabled(): List<DwsConversationEntity>

    @Query("SELECT * FROM dws_conversations WHERE id = :id")
    suspend fun get(id: String): DwsConversationEntity?

    @Query(
        "UPDATE dws_conversations SET authorizationId = :authorizationId, " +
            "authStatus = :authStatus, isAvailable = :isAvailable, " +
            "collectionEnabled = :collection, uploadEnabled = :upload, " +
            "aiAnalysisEnabled = :ai, enabled = :collection, name = :name, type = :type " +
            "WHERE id = :id"
    )
    suspend fun updateAuthorization(
        id: String,
        authorizationId: Long?,
        authStatus: String,
        isAvailable: Boolean,
        collection: Boolean,
        upload: Boolean,
        ai: Boolean,
        name: String,
        type: String,
    )

    @Query(
        "UPDATE dws_conversations SET lastSyncStatus = :status, lastSyncError = :error, " +
            "lastSyncAt = :at WHERE id = :id"
    )
    suspend fun setSyncState(id: String, status: String, error: String?, at: Long = System.currentTimeMillis())

    @Upsert
    suspend fun upsertAll(items: List<DwsConversationEntity>)

    @Query("UPDATE dws_conversations SET enabled = :enabled WHERE id = :id")
    suspend fun setEnabled(id: String, enabled: Boolean)

    @Query("UPDATE dws_conversations SET lastSyncAt = :at WHERE id = :id")
    suspend fun markSynced(id: String, at: Long)

    @Query("UPDATE dws_conversations SET lastMessageAt = :at WHERE id = :id")
    suspend fun markMessage(id: String, at: Long)

    @Query(
        "DELETE FROM dws_conversations WHERE id LIKE 'mock:%' " +
            "OR id IN ('cid-project', 'uid-lin', 'cid-ops')"
    )
    suspend fun clearMock()
}

@Dao
interface DwsMessageDao {

    @Query(
        "SELECT * FROM dws_messages WHERE conversationId = :conversationId " +
            "ORDER BY sentAt DESC, externalId DESC LIMIT :limit"
    )
    fun observeConversation(conversationId: String, limit: Int = 200): Flow<List<DwsMessageEntity>>

    @Query("SELECT * FROM dws_messages ORDER BY sentAt DESC, externalId DESC LIMIT :limit")
    fun observeRecent(limit: Int = 200): Flow<List<DwsMessageEntity>>

    @Query("SELECT COUNT(*) FROM dws_messages WHERE conversationId = :conversationId")
    suspend fun countForConversation(conversationId: String): Int

    @Query(
        "SELECT * FROM dws_messages WHERE conversationId = :conversationId " +
            "AND syncStatus = 'local' ORDER BY sentAt LIMIT :limit"
    )
    suspend fun localOnlyForConversation(conversationId: String, limit: Int = 200): List<DwsMessageEntity>

    @Insert(onConflict = OnConflictStrategy.IGNORE)
    suspend fun insertAll(items: List<DwsMessageEntity>): List<Long>

    @Query("UPDATE dws_messages SET syncStatus = :status WHERE source = :source AND externalId = :externalId")
    suspend fun markSyncStatus(source: String, externalId: String, status: String)

    @Query(
        "DELETE FROM dws_messages WHERE externalId LIKE 'mock:%' " +
            "OR conversationId IN ('cid-project', 'uid-lin', 'cid-ops')"
    )
    suspend fun clearMock()
}

@Dao
interface DwsCursorDao {

    @Query("SELECT * FROM dws_cursors WHERE source = :source AND conversationId = :conversationId")
    suspend fun get(source: String, conversationId: String): DwsCursorEntity?

    @Upsert
    suspend fun upsert(cursor: DwsCursorEntity)

    @Query(
        "DELETE FROM dws_cursors WHERE conversationId LIKE 'mock:%' " +
            "OR conversationId IN ('cid-project', 'uid-lin', 'cid-ops')"
    )
    suspend fun clearMock()
}

@Dao
interface DwsOutboxDao {

    @Insert(onConflict = OnConflictStrategy.IGNORE)
    suspend fun enqueue(item: DwsOutboxEntity): Long

    @Query("SELECT * FROM dws_outbox WHERE status IN ('pending', 'failed') AND attempts < 3 ORDER BY id LIMIT :limit")
    suspend fun pending(limit: Int = 50): List<DwsOutboxEntity>

    @Query("SELECT COUNT(*) FROM dws_outbox WHERE status = 'pending'")
    fun observePendingCount(): Flow<Int>

    @Query("SELECT COUNT(*) FROM dws_outbox WHERE status = 'failed'")
    fun observeFailedCount(): Flow<Int>

    @Query("SELECT COUNT(*) FROM dws_outbox WHERE status = 'blocked'")
    fun observeBlockedCount(): Flow<Int>

    @Query(
        "UPDATE dws_outbox SET status = 'blocked', lastError = :reason, updatedAt = :at " +
            "WHERE id = :id"
    )
    suspend fun block(id: Long, reason: String, at: Long = System.currentTimeMillis())

    @Query("SELECT * FROM dws_outbox WHERE status = 'blocked'")
    suspend fun allBlocked(): List<DwsOutboxEntity>

    @Query("SELECT * FROM dws_outbox WHERE status IN ('pending', 'failed')")
    suspend fun allUnsent(): List<DwsOutboxEntity>

    @Query("UPDATE dws_outbox SET status = 'pending', lastError = NULL, updatedAt = :at WHERE id IN (:ids)")
    suspend fun unblock(ids: List<Long>, at: Long = System.currentTimeMillis())

    @Query("UPDATE dws_outbox SET status = :status, attempts = attempts + 1, lastError = :error, updatedAt = :at WHERE id = :id")
    suspend fun mark(id: Long, status: String, error: String?, at: Long = System.currentTimeMillis())

    @Query("UPDATE dws_outbox SET status = 'pending', lastError = :error, updatedAt = :at WHERE id = :id")
    suspend fun retry(id: Long, error: String?, at: Long = System.currentTimeMillis())

    @Query("DELETE FROM dws_outbox WHERE status = 'uploaded'")
    suspend fun clearUploaded()

    @Query(
        "DELETE FROM dws_outbox WHERE externalId LIKE 'mock:%' " +
            "OR payloadJson LIKE '%\"conversation_id\":\"cid-project\"%' " +
            "OR payloadJson LIKE '%\"conversation_id\":\"uid-lin\"%' " +
            "OR payloadJson LIKE '%\"conversation_id\":\"cid-ops\"%'"
    )
    suspend fun clearMock()
}

@Dao
interface DwsAccountDao {

    @Query("SELECT * FROM dws_account WHERE id = 1")
    fun observe(): Flow<DwsAccountEntity?>

    @Query("SELECT * FROM dws_account WHERE id = 1")
    suspend fun get(): DwsAccountEntity?

    @Upsert
    suspend fun upsert(account: DwsAccountEntity)
}
