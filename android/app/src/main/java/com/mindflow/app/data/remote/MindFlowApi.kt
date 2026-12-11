package com.mindflow.app.data.remote

import com.mindflow.app.data.model.Task
import kotlinx.serialization.json.Json
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.logging.HttpLoggingInterceptor
import retrofit2.Retrofit
import com.jakewharton.retrofit2.converter.kotlinx.serialization.asConverterFactory
import retrofit2.http.Body
import retrofit2.http.GET
import retrofit2.http.POST
import retrofit2.http.Path
import java.util.concurrent.TimeUnit

/**
 * 与 Django / DRF 后端的接口约定。
 * 任务状态只由后端推进，客户端只提交用户决策，避免多端状态冲突。
 */
interface MindFlowApi {

    @GET("api/v1/tasks")
    suspend fun getTasks(): List<Task>

    @GET("api/v1/events")
    suspend fun getEvents(): List<com.mindflow.app.data.model.EventItem>

    @POST("api/v1/tasks/{id}/approve")
    suspend fun approveTask(@Path("id") taskId: String): Task

    @POST("api/v1/tasks/{id}/reject")
    suspend fun rejectTask(@Path("id") taskId: String, @Body body: DecisionRequest): Task

    @POST("api/v1/tasks/{id}/review")
    suspend fun reviewTask(@Path("id") taskId: String, @Body body: ReviewRequest): Task

    @POST("api/v1/events/{id}/convert")
    suspend fun convertEvent(@Path("id") eventId: String): Task
}

@kotlinx.serialization.Serializable
data class DecisionRequest(val reason: String = "")

@kotlinx.serialization.Serializable
data class ReviewRequest(val decision: String, val note: String = "")

object ApiFactory {

    private val json = Json {
        ignoreUnknownKeys = true
        encodeDefaults = true
        explicitNulls = false
    }

    fun create(baseUrl: String): MindFlowApi {
        val logging = HttpLoggingInterceptor().apply {
            level = HttpLoggingInterceptor.Level.BASIC
        }
        val client = OkHttpClient.Builder()
            .connectTimeout(15, TimeUnit.SECONDS)
            .readTimeout(30, TimeUnit.SECONDS)
            .addInterceptor(logging)
            .build()

        return Retrofit.Builder()
            .baseUrl(baseUrl)
            .client(client)
            .addConverterFactory(json.asConverterFactory("application/json".toMediaType()))
            .build()
            .create(MindFlowApi::class.java)
    }
}
