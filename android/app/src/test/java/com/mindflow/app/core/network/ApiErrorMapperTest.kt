package com.mindflow.app.core.network

import java.io.IOException
import java.net.SocketTimeoutException
import kotlinx.serialization.SerializationException
import org.junit.Assert.assertEquals
import org.junit.Test

class ApiErrorMapperTest {
    @Test
    fun `socket timeout maps to timeout`() {
        assertEquals(AppError.Timeout, ApiErrorMapper.fromThrowable(SocketTimeoutException()))
    }

    @Test
    fun `io exception maps to network`() {
        assertEquals(AppError.Network, ApiErrorMapper.fromThrowable(IOException("offline")))
    }

    @Test
    fun `serialization exception maps to serialization`() {
        assertEquals(
            AppError.Serialization,
            ApiErrorMapper.fromThrowable(SerializationException("bad json")),
        )
    }
}
