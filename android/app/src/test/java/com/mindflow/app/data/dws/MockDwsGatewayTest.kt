package com.mindflow.app.data.dws

import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class MockDwsGatewayTest {

    @Test
    fun historyUsesCursorAndReportsCompleteness() = runBlocking {
        val gateway = MockDwsGateway()

        val first = gateway.syncHistory("mock:cid-project", null, limit = 50)
        assertEquals(3, first.messages.size)
        assertTrue(first.hasMore)
        assertFalse(first.complete)
        assertEquals("3", first.nextCursor)

        val second = gateway.syncHistory("mock:cid-project", first.nextCursor, limit = 50)
        assertEquals(3, second.messages.size)
        assertFalse(second.hasMore)
        assertTrue(second.complete)
        assertEquals(null, second.nextCursor)
    }

    @Test
    fun externalIdsAreStableAcrossCalls() = runBlocking {
        val gateway = MockDwsGateway()
        val first = gateway.syncHistory("mock:cid-project", null, limit = 50)
        val second = gateway.syncHistory("mock:cid-project", null, limit = 50)

        assertEquals(first.messages.map { it.externalId }, second.messages.map { it.externalId })
    }

    @Test
    fun conversationsAreExplicitSelectableScopes() = runBlocking {
        val gateway = MockDwsGateway()
        val conversations = gateway.listConversations()

        assertEquals(3, conversations.size)
        // M7.2: every conversation defaults to unauthorized collection/upload/AI.
        assertTrue(conversations.all { !it.enabled })
        assertTrue(conversations.all { it.authStatus == "unauthorized" })
        assertFalse(conversations.any { it.collectionEnabled || it.uploadEnabled || it.aiAnalysisEnabled })
        assertEquals(setOf("group", "direct"), conversations.map { it.type }.toSet())
    }
}
