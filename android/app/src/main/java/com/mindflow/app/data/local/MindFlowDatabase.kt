package com.mindflow.app.data.local

import androidx.room.Dao
import androidx.room.Database
import androidx.room.Entity
import androidx.room.Query
import androidx.room.RoomDatabase
import androidx.room.Upsert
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
    entities = [CachedItemEntity::class],
    version = 1,
    exportSchema = false,
)
abstract class MindFlowDatabase : RoomDatabase() {
    abstract fun cachedItemDao(): CachedItemDao
}
