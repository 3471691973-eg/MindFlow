package com.mindflow.app.util

import com.mindflow.app.data.dws.DwsConversation

/** Pure authorization/sync-state helpers shared by repository, UI and tests. */
object DwsAuthorizationFormat {
    const val UNAUTHORIZED = "unauthorized"
    const val AUTHORIZED = "authorized"
    const val PAUSED = "paused"
    const val REVOKED = "revoked"
    const val UNAVAILABLE = "unavailable"

    fun effectiveStatus(authStatus: String, isAvailable: Boolean): String =
        if (!isAvailable) UNAVAILABLE else authStatus

    fun canCollect(conversation: DwsConversation): Boolean =
        conversation.isAvailable &&
            conversation.authStatus == AUTHORIZED &&
            conversation.collectionEnabled

    fun canUpload(conversation: DwsConversation): Boolean =
        canCollect(conversation) && conversation.uploadEnabled

    fun canAnalyze(conversation: DwsConversation): Boolean =
        canUpload(conversation) && conversation.aiAnalysisEnabled

    fun canCollect(authStatus: String, isAvailable: Boolean, collection: Boolean): Boolean =
        isAvailable && authStatus == AUTHORIZED && collection

    fun canUpload(
        authStatus: String,
        isAvailable: Boolean,
        collection: Boolean,
        upload: Boolean,
    ): Boolean = canCollect(authStatus, isAvailable, collection) && upload

    fun canAnalyze(
        authStatus: String,
        isAvailable: Boolean,
        collection: Boolean,
        upload: Boolean,
        ai: Boolean,
    ): Boolean = canUpload(authStatus, isAvailable, collection, upload) && ai

    fun statusLabel(conversation: DwsConversation): String =
        statusLabel(effectiveStatus(conversation.authStatus, conversation.isAvailable))

    fun statusLabel(status: String): String = when (status) {
        UNAUTHORIZED -> "未授权"
        AUTHORIZED -> "已授权"
        PAUSED -> "已暂停"
        REVOKED -> "已撤销"
        UNAVAILABLE -> "会话不可用"
        else -> status
    }

    fun syncStateLabel(conversation: DwsConversation, syncing: Boolean = false): String = when {
        !conversation.isAvailable -> "会话不可用"
        conversation.authStatus == REVOKED -> "已撤销（不采集/不上传/不分析）"
        conversation.authStatus == PAUSED -> "已暂停"
        conversation.authStatus == UNAUTHORIZED -> "尚未授权"
        syncing || conversation.lastSyncStatus == "syncing" -> "正在同步"
        conversation.lastSyncStatus == "succeeded" -> "同步成功"
        conversation.lastSyncStatus == "partial" -> "同步不完整"
        conversation.lastSyncStatus == "failed" -> "同步失败"
        else -> "已授权但尚未同步"
    }

    fun permissionDeniedReason(conversation: DwsConversation): String? = when {
        !conversation.isAvailable -> "会话不可用"
        conversation.authStatus == UNAUTHORIZED -> "会话未授权"
        conversation.authStatus == PAUSED -> "会话授权已暂停"
        conversation.authStatus == REVOKED -> "会话授权已撤销"
        conversation.authStatus != AUTHORIZED -> "权限不足"
        !conversation.collectionEnabled -> "未开启采集权限"
        !conversation.uploadEnabled -> "未开启上传权限"
        !conversation.aiAnalysisEnabled -> "未开启 AI 分析权限"
        else -> null
    }
}
