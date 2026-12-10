package com.mindflow.app.core.database

import androidx.room.Database
import androidx.room.RoomDatabase

@Database(
    entities = [CachedMessageEntity::class],
    version = 1,
    exportSchema = true,
)
abstract class MindFlowDatabase : RoomDatabase() {
    abstract fun cachedMessageDao(): CachedMessageDao
}
