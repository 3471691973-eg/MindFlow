package com.mindflow.app.core.network

import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.Json
import okhttp3.MediaType.Companion.toMediaType
import org.junit.Assert.assertEquals
import org.junit.Assume.assumeTrue
import org.junit.Test
import retrofit2.Retrofit
import retrofit2.converter.kotlinx.serialization.asConverterFactory

/**
 * Optional integration check against a locally running Django backend.
 *
 * Run with:
 *   ./gradlew :app:testDebugUnitTest -PmindflowIntegration=1 \
 *     --tests "com.mindflow.app.core.network.HealthApiIntegrationTest"
 *
 * Skipped by default so normal unit-test runs do not require a server.
 */
class HealthApiIntegrationTest {
    @Test
    fun `real backend health is parsed by the android network stack`() = runBlocking {
        assumeTrue(
            "Set -PmindflowIntegration=1 and start the backend on 127.0.0.1:8000",
            System.getProperty("mindflow.integration") == "1",
        )

        val json = Json {
            ignoreUnknownKeys = true
            explicitNulls = false
            coerceInputValues = true
        }
        val retrofit = Retrofit.Builder()
            .baseUrl("http://127.0.0.1:8000/api/v1/")
            .addConverterFactory(json.asConverterFactory("application/json".toMediaType()))
            .build()

        val health = retrofit.create(HealthApi::class.java).health()

        assertEquals("ok", health.status)
        assertEquals("mindflow-api", health.service)
        assertEquals("0.1.0", health.version)
        assertEquals("ok", health.database)
    }
}
