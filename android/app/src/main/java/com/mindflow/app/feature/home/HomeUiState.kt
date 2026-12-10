package com.mindflow.app.feature.home

sealed interface HomeUiState {
    data object Idle : HomeUiState
    data object Loading : HomeUiState
    data class Success(
        val version: String,
        val environment: String,
        val database: String,
    ) : HomeUiState
    data class ConnectionFailed(val message: String) : HomeUiState
    data class ServiceUnavailable(val message: String) : HomeUiState
    data class Error(val message: String) : HomeUiState
}
