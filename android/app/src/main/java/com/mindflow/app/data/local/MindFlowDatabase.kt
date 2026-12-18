package com.mindflow.app.data.local

import androidx.room.Dao
import androidx.room.Database
import androidx.room.Entity
import androidx.room.Query
import androidx.room.RoomDatabase
import androidx.room.Upsert
import androidx.room.migration.Migration
import androidx.sqlite.db.SupportSQLiteDatabase
import kotlinx.coroutines.flow.Flow

/**
 * 离线缓存采用“kind + JSON payload”的通用表，
 * 便于任务、事件、记忆在断网时统一缓存，恢复网络后再同步。
 */
@Entity(tableName = "cached_items", primaryKeys = ["kind", "id"])
data class CachedItemEntity(
    val kind: String,
    val id: String,
    val payload: String,
    val updatedAt: Long,
)

@Dao
interface CachedItemDao {

    @Query("SELECT * FROM cached_items WHERE kind = :kind ORDER BY updatedAt DESC")
    fun observe(kind: String): Flow<List<CachedItemEntity>>

    @Query("SELECT * FROM cached_items WHERE kind = :kind")
    suspend fun getByKind(kind: String): List<CachedItemEntity>

    @Upsert
    suspend fun upsertAll(items: List<CachedItemEntity>)

    @Query("DELETE FROM cached_items WHERE kind = :kind AND id = :id")
    suspend fun delete(kind: String, id: String)

    @Query("DELETE FROM cached_items WHERE kind = :kind")
    suspend fun clearKind(kind: String)
}

@Database(
    entities = [
        CachedItemEntity::class,
        DwsConversationEntity::class,
        DwsMessageEntity::class,
        DwsCursorEntity::class,
        DwsOutboxEntity::class,
        DwsAccountEntity::class,
    ],
    version = 4,
    exportSchema = false,
)
abstract class MindFlowDatabase : RoomDatabase() {
    abstract fun cachedItemDao(): CachedItemDao
    abstract fun dwsConversationDao(): DwsConversationDao
    abstract fun dwsMessageDao(): DwsMessageDao
    abstract fun dwsCursorDao(): DwsCursorDao
    abstract fun dwsOutboxDao(): DwsOutboxDao
    abstract fun dwsAccountDao(): DwsAccountDao
}

val MIGRATION_3_4 = object : Migration(3, 4) {
    override fun migrate(db: SupportSQLiteDatabase) {
        // M7.2: explicit per-conversation authorization. Existing rows are
        // intentionally reset to unauthorized (previous local toggles are not
        // treated as upload/AI consent).
        db.execSQL("ALTER TABLE `dws_conversations` ADD COLUMN `authorizationId` INTEGER")
        db.execSQL("ALTER TABLE `dws_conversations` ADD COLUMN `authStatus` TEXT NOT NULL DEFAULT 'unauthorized'")
        db.execSQL("ALTER TABLE `dws_conversations` ADD COLUMN `isAvailable` INTEGER NOT NULL DEFAULT 1")
        db.execSQL("ALTER TABLE `dws_conversations` ADD COLUMN `collectionEnabled` INTEGER NOT NULL DEFAULT 0")
        db.execSQL("ALTER TABLE `dws_conversations` ADD COLUMN `uploadEnabled` INTEGER NOT NULL DEFAULT 0")
        db.execSQL("ALTER TABLE `dws_conversations` ADD COLUMN `aiAnalysisEnabled` INTEGER NOT NULL DEFAULT 0")
        db.execSQL("ALTER TABLE `dws_conversations` ADD COLUMN `lastSyncStatus` TEXT NOT NULL DEFAULT 'never'")
        db.execSQL("ALTER TABLE `dws_conversations` ADD COLUMN `lastSyncError` TEXT")
        db.execSQL("UPDATE `dws_conversations` SET `enabled` = 0")
        db.execSQL("ALTER TABLE `dws_outbox` ADD COLUMN `conversationId` TEXT NOT NULL DEFAULT ''")
    }
}

val MIGRATION_2_3 = object : Migration(2, 3) {
    override fun migrate(db: SupportSQLiteDatabase) {
        // Explicit scope: newly listed conversations start disabled until the
        // user selects which chats to collect.
        db.execSQL("UPDATE `dws_conversations` SET `enabled` = 0")
    }
}

val MIGRATION_1_2 = object : Migration(1, 2) {
    override fun migrate(db: SupportSQLiteDatabase) {
        db.execSQL(
            """
            CREATE TABLE IF NOT EXISTS `dws_conversations` (
                `id` TEXT NOT NULL,
                `name` TEXT NOT NULL,
                `type` TEXT NOT NULL,
                `enabled` INTEGER NOT NULL,
                `lastSyncAt` INTEGER,
                `lastMessageAt` INTEGER,
                `unreadCount` INTEGER NOT NULL,
                PRIMARY KEY(`id`)
            )
            """.trimIndent()
        )
        db.execSQL("CREATE INDEX IF NOT EXISTS `index_dws_conversations_enabled` ON `dws_conversations` (`enabled`)")
        db.execSQL("CREATE INDEX IF NOT EXISTS `index_dws_conversations_lastMessageAt` ON `dws_conversations` (`lastMessageAt`)")

        db.execSQL(
            """
            CREATE TABLE IF NOT EXISTS `dws_messages` (
                `source` TEXT NOT NULL,
                `externalId` TEXT NOT NULL,
                `conversationId` TEXT NOT NULL,
                `conversationType` TEXT NOT NULL,
                `conversationName` TEXT NOT NULL,
                `senderId` TEXT,
                `senderName` TEXT,
                `messageType` TEXT NOT NULL,
                `content` TEXT NOT NULL,
                `contentStatus` TEXT NOT NULL,
                `sentAt` INTEGER NOT NULL,
                `editedAt` INTEGER,
                `replyToMessageId` TEXT,
                `attachmentsJson` TEXT NOT NULL,
                `rawMetadataJson` TEXT,
                `collectedAt` INTEGER NOT NULL,
                `syncStatus` TEXT NOT NULL,
                `createdAt` INTEGER NOT NULL,
                PRIMARY KEY(`source`, `externalId`)
            )
            """.trimIndent()
        )
        db.execSQL("CREATE INDEX IF NOT EXISTS `index_dws_messages_conversationId_sentAt` ON `dws_messages` (`conversationId`, `sentAt`)")
        db.execSQL("CREATE INDEX IF NOT EXISTS `index_dws_messages_syncStatus` ON `dws_messages` (`syncStatus`)")

        db.execSQL(
            """
            CREATE TABLE IF NOT EXISTS `dws_cursors` (
                `source` TEXT NOT NULL,
                `conversationId` TEXT NOT NULL,
                `cursor` TEXT,
                `complete` INTEGER NOT NULL,
                `updatedAt` INTEGER NOT NULL,
                PRIMARY KEY(`source`, `conversationId`)
            )
            """.trimIndent()
        )

        db.execSQL(
            """
            CREATE TABLE IF NOT EXISTS `dws_outbox` (
                `id` INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL,
                `source` TEXT NOT NULL,
                `externalId` TEXT NOT NULL,
                `payloadJson` TEXT NOT NULL,
                `status` TEXT NOT NULL,
                `attempts` INTEGER NOT NULL,
                `lastError` TEXT,
                `createdAt` INTEGER NOT NULL,
                `updatedAt` INTEGER NOT NULL
            )
            """.trimIndent()
        )
        db.execSQL("CREATE INDEX IF NOT EXISTS `index_dws_outbox_status` ON `dws_outbox` (`status`)")
        db.execSQL("CREATE UNIQUE INDEX IF NOT EXISTS `index_dws_outbox_source_externalId` ON `dws_outbox` (`source`, `externalId`)")

        db.execSQL(
            """
            CREATE TABLE IF NOT EXISTS `dws_account` (
                `id` INTEGER NOT NULL,
                `displayName` TEXT NOT NULL,
                `status` TEXT NOT NULL,
                `backend` TEXT NOT NULL,
                `isMock` INTEGER NOT NULL,
                `lastCheckedAt` INTEGER NOT NULL,
                PRIMARY KEY(`id`)
            )
            """.trimIndent()
        )
    }
}
