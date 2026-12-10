package com.mindflow.app.feature.home

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.mindflow.app.core.network.ApiResult
import com.mindflow.app.core.network.AppError
import com.mindflow.app.feature.home.data.HealthRepository
import dagger.hilt.android.lifecycle.HiltViewModel
import javax.inject.Inject
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch

@HiltViewModel
class HomeViewModel @Inject constructor(
    private val healthRepository: HealthRepository,
) : ViewModel() {
    private val _uiState = MutableStateFlow<HomeUiState>(HomeUiState.Idle)
    val uiState: StateFlow<HomeUiState> = _uiState.asStateFlow()

    fun checkConnection() {
        if (_uiState.value is HomeUiState.Loading) return

        viewModelScope.launch {
            _uiState.value = HomeUiState.Loading
            _uiState.value = when (val result = healthRepository.checkHealth()) {
                is ApiResult.Success -> {
                    val health = result.data
                    if (health.status == "ok" && health.database == "ok") {
                        HomeUiState.Success(
                            version = health.version,
                            environment = health.environment,
                            database = health.database,
                        )
                    } else {
                        HomeUiState.ServiceUnavailable(
                            "服务状态：${health.status}，数据库：${health.database}",
                        )
                    }
                }
                is ApiResult.Failure -> result.error.toUiState()
            }
        }
    }

    private fun AppError.toUiState(): HomeUiState = when (this) {
        AppError.Network, AppError.Timeout -> HomeUiState.ConnectionFailed("无法连接后端（网络错误或超时）")
        is AppError.Api -> {
            if (status >= 500) {
                HomeUiState.ServiceUnavailable("后端服务不可用（HTTP $status）")
            } else {
                HomeUiState.Error("请求失败（HTTP $status）")
            }
        }
        is AppError.Unauthorized -> HomeUiState.Error("未授权（HTTP 401）")
        AppError.Serialization -> HomeUiState.Error("后端响应格式无法解析")
        is AppError.Unknown -> HomeUiState.Error("未知错误：${cause::class.simpleName}")
    }
}
