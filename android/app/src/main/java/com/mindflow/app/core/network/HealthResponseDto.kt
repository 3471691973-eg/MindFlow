package com.mindflow.app.core.network

import kotlinx.serialization.Serializable

@Serializable
data class HealthResponseDto(
    val status: String,
    val service: String,
    val version: String,
    val environment: String,
    val timestamp: String,
    val database: String,
)
