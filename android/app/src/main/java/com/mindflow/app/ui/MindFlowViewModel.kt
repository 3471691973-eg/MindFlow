package com.mindflow.app.ui

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.mindflow.app.MindFlowApplication
import com.mindflow.app.data.model.MemoryCategory
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.launch

class MindFlowViewModel(application: Application) : AndroidViewModel(application) {

    private val app = application as MindFlowApplication
    private val repository = app.repository
    private val dwsRepository = app.dwsRepository

    val dwsState = dwsRepository.state
    val dwsConversations = dwsRepository.conversations
    val dwsRecentMessages = dwsRepository.recentMessages
    val dwsPendingUploads = dwsRepository.pendingUploads
    val dwsFailedUploads = dwsRepository.failedUploads
    val dwsInsights = dwsRepository.insights

    fun dwsMessages(conversationId: String): Flow<List<com.mindflow.app.data.dws.DwsMessage>> =
        dwsRepository.messages(conversationId)

    fun refreshDws() {
        viewModelScope.launch {
            dwsRepository.refreshStatus()
            dwsRepository.loadConversations()
            dwsRepository.loadInsights()
        }
    }

    fun confirmDwsInsight(id: Long) {
        viewModelScope.launch { dwsRepository.confirmInsight(id) }
    }

    fun ignoreDwsInsight(id: Long) {
        viewModelScope.launch { dwsRepository.ignoreInsight(id) }
    }

    fun syncDwsHistory(conversationId: String) {
        viewModelScope.launch { dwsRepository.syncHistory(conversationId) }
    }

    fun setDwsConversationEnabled(conversationId: String, enabled: Boolean) {
        viewModelScope.launch { dwsRepository.setConversationEnabled(conversationId, enabled) }
    }

    fun startDwsRealtime() {
        val context = getApplication<Application>()
        androidx.core.content.ContextCompat.startForegroundService(
            context,
            android.content.Intent(context, com.mindflow.app.service.DwsStreamForegroundService::class.java)
                .setAction(com.mindflow.app.service.DwsStreamForegroundService.ACTION_START),
        )
    }

    fun stopDwsRealtime() {
        val context = getApplication<Application>()
        context.startService(
            android.content.Intent(context, com.mindflow.app.service.DwsStreamForegroundService::class.java)
                .setAction(com.mindflow.app.service.DwsStreamForegroundService.ACTION_STOP),
        )
    }

    fun uploadDwsPending() {
        viewModelScope.launch { dwsRepository.uploadPending() }
    }

    val tasks = repository.tasks
    val events = repository.events
    val memories = repository.memories
    val devices = repository.devices

    val session = repository.session
    val authBusy = repository.authBusy
    val authError = repository.authError

    val chat = repository.chat
    val chatBusy = repository.chatBusy
    val chatError = repository.chatError

    val memoryBusy = repository.memoryBusy
    val memoryError = repository.memoryError

    // ---------------------------------------------------------------
    // 登录态
    // ---------------------------------------------------------------

    fun login(username: String, password: String) {
        viewModelScope.launch { repository.login(username, password) }
    }

    fun register(
        username: String,
        email: String,
        password: String,
        passwordConfirm: String,
        displayName: String,
    ) {
        viewModelScope.launch {
            repository.register(username, email, password, passwordConfirm, displayName)
        }
    }

    fun enterLocalDemo() {
        repository.enterLocalDemo()
    }

    fun logout() {
        viewModelScope.launch { repository.logout() }
    }

    fun clearAuthError() {
        repository.clearAuthError()
    }

    // ---------------------------------------------------------------
    // AI 对话
    // ---------------------------------------------------------------

    fun sendChat(text: String) {
        viewModelScope.launch { repository.sendChat(text) }
    }

    fun loadChat() {
        viewModelScope.launch { repository.loadChat() }
    }

    // ---------------------------------------------------------------
    // 任务 / 事件（本地演示状态机）
    // ---------------------------------------------------------------

    fun approveTask(taskId: String) {
        viewModelScope.launch { repository.approveTask(taskId) }
    }

    fun rejectTask(taskId: String, reason: String) {
        viewModelScope.launch { repository.rejectTask(taskId, reason) }
    }

    fun reviewTask(taskId: String, accept: Boolean, note: String = "") {
        viewModelScope.launch { repository.reviewTask(taskId, accept, note) }
    }

    fun cancelTask(taskId: String) {
        viewModelScope.launch { repository.cancelTask(taskId) }
    }

    fun retryTask(taskId: String) {
        viewModelScope.launch { repository.retryTask(taskId) }
    }

    fun addTask(title: String, onCreated: (String) -> Unit) {
        viewModelScope.launch {
            val id = repository.addTask(title)
            onCreated(id)
        }
    }

    fun convertEvent(eventId: String, onCreated: (String) -> Unit) {
        viewModelScope.launch {
            repository.convertEvent(eventId)?.let(onCreated)
        }
    }

    fun mergeEvent(eventId: String) {
        viewModelScope.launch { repository.mergeEvent(eventId) }
    }

    fun ignoreEvent(eventId: String) {
        viewModelScope.launch { repository.ignoreEvent(eventId) }
    }

    // ---------------------------------------------------------------
    // 记忆
    // ---------------------------------------------------------------

    fun addMemory(content: String, category: MemoryCategory) {
        viewModelScope.launch { repository.addMemory(content, category) }
    }

    fun deleteMemory(memoryId: String) {
        viewModelScope.launch { repository.deleteMemory(memoryId) }
    }

    fun refreshFromServer() {
        viewModelScope.launch { repository.refreshFromServer() }
    }
}
