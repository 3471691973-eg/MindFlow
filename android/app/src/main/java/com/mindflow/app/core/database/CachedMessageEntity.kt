package com.mindflow.app.core.database

import androidx.room.Entity
import androidx.room.PrimaryKey

@Entity(tableName = "cached_messages")
data class CachedMessageEntity(
    @PrimaryKey val id: Long,
    val content: String,
    val cachedAt: Long,
)
