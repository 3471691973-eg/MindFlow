package com.mindflow.app.feature.home.data

import com.mindflow.app.core.di.IoDispatcher
import com.mindflow.app.core.network.ApiErrorMapper
import com.mindflow.app.core.network.ApiResult
import com.mindflow.app.core.network.HealthApi
import com.mindflow.app.core.network.HealthResponseDto
import javax.inject.Inject
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.withContext

class DefaultHealthRepository @Inject constructor(
    private val healthApi: HealthApi,
    @param:IoDispatcher private val ioDispatcher: CoroutineDispatcher,
) : HealthRepository {
    override suspend fun checkHealth(): ApiResult<HealthResponseDto> = withContext(ioDispatcher) {
        try {
            ApiResult.Success(healthApi.health())
        } catch (cancellation: CancellationException) {
            throw cancellation
        } catch (throwable: Throwable) {
            ApiResult.Failure(ApiErrorMapper.fromThrowable(throwable))
        }
    }
}
