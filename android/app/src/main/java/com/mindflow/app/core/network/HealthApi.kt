package com.mindflow.app.core.network

import retrofit2.http.GET

interface HealthApi {
    @GET("health/")
    suspend fun health(): HealthResponseDto
}
