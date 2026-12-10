package com.mindflow.app.feature.home.data

import com.mindflow.app.core.network.ApiResult
import com.mindflow.app.core.network.HealthResponseDto

interface HealthRepository {
    suspend fun checkHealth(): ApiResult<HealthResponseDto>
}
