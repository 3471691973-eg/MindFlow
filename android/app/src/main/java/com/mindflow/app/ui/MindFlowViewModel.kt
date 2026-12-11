package com.mindflow.app.ui

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.mindflow.app.MindFlowApplication
import com.mindflow.app.data.model.MemoryKind
import kotlinx.coroutines.launch

class MindFlowViewModel(application: Application) : AndroidViewModel(application) {

    private val repository = (application as MindFlowApplication).repository

    val tasks = repository.tasks
    val events = repository.events
    val memories = repository.memories
    val devices = repository.devices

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

    fun addMemory(
        content: String,
        kind: MemoryKind = MemoryKind.FACT,
        source: String = "用户手动添加",
    ) {
        viewModelScope.launch { repository.addMemory(content, kind, source) }
    }

    fun deleteMemory(memoryId: String) {
        viewModelScope.launch { repository.deleteMemory(memoryId) }
    }

    fun refreshFromServer() {
        viewModelScope.launch { repository.refreshFromServer() }
    }
}
