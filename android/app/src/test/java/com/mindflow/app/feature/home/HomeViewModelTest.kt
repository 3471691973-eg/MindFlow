package com.mindflow.app.feature.home

import com.mindflow.app.core.network.ApiResult
import com.mindflow.app.core.network.AppError
import com.mindflow.app.core.network.HealthResponseDto
import com.mindflow.app.feature.home.data.HealthRepository
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.StandardTestDispatcher
import kotlinx.coroutines.test.advanceUntilIdle
import kotlinx.coroutines.test.resetMain
import kotlinx.coroutines.test.runTest
import kotlinx.coroutines.test.setMain
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test

@OptIn(ExperimentalCoroutinesApi::class)
class HomeViewModelTest {
    private val dispatcher = StandardTestDispatcher()

    @Before
    fun setUp() {
        Dispatchers.setMain(dispatcher)
    }

    @After
    fun tearDown() {
        Dispatchers.resetMain()
    }

    @Test
    fun `ok health response becomes success state`() = runTest(dispatcher) {
        val viewModel = HomeViewModel(
            FakeHealthRepository(ApiResult.Success(healthResponse())),
        )

        viewModel.checkConnection()
        advanceUntilIdle()

        assertEquals(
            HomeUiState.Success(version = "0.1.0", environment = "test", database = "ok"),
            viewModel.uiState.value,
        )
    }

    @Test
    fun `degraded health response becomes service unavailable`() = runTest(dispatcher) {
        val viewModel = HomeViewModel(
            FakeHealthRepository(ApiResult.Success(healthResponse(status = "degraded", database = "unavailable"))),
        )

        viewModel.checkConnection()
        advanceUntilIdle()

        assertTrue(viewModel.uiState.value is HomeUiState.ServiceUnavailable)
    }

    @Test
    fun `network failure becomes connection failed`() = runTest(dispatcher) {
        val viewModel = HomeViewModel(
            FakeHealthRepository(ApiResult.Failure(AppError.Network)),
        )

        viewModel.checkConnection()
        advanceUntilIdle()

        assertTrue(viewModel.uiState.value is HomeUiState.ConnectionFailed)
    }

    @Test
    fun `http 503 becomes service unavailable`() = runTest(dispatcher) {
        val viewModel = HomeViewModel(
            FakeHealthRepository(
                ApiResult.Failure(AppError.Api(503, "HTTP_503", "unavailable", null)),
            ),
        )

        viewModel.checkConnection()
        advanceUntilIdle()

        assertTrue(viewModel.uiState.value is HomeUiState.ServiceUnavailable)
    }

    private fun healthResponse(
        status: String = "ok",
        database: String = "ok",
    ) = HealthResponseDto(
        status = status,
        service = "mindflow-api",
        version = "0.1.0",
        environment = "test",
        timestamp = "2026-12-10T00:00:00Z",
        database = database,
    )
}

private class FakeHealthRepository(
    private val result: ApiResult<HealthResponseDto>,
) : HealthRepository {
    override suspend fun checkHealth(): ApiResult<HealthResponseDto> = result
}
