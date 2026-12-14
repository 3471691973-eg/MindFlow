package com.mindflow.app.data.dws

import kotlinx.coroutines.flow.Flow

/**
 * Stable DWS adapter boundary.
 *
 * The Android implementation may be a process bridge today and an AAR/JNI
 * binding later; callers must not depend on CLI command strings.
 */
interface DwsGateway {
    val isMock: Boolean

    suspend fun status(): DwsStatus

    suspend fun listConversations(): List<DwsConversation>

    suspend fun syncHistory(
        conversationId: String,
        cursor: String?,
        limit: Int = 50,
    ): DwsHistoryPage

    fun subscribe(conversationIds: Set<String>): Flow<DwsMessage>

    suspend fun close()
}
