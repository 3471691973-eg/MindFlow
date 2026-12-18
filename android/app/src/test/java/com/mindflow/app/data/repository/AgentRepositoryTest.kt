package com.mindflow.app.data.repository

import android.app.Application
import androidx.test.core.app.ApplicationProvider
import com.mindflow.app.data.remote.AgentApi
import com.mindflow.app.data.remote.AiApi
import com.mindflow.app.data.remote.AuthApi
import com.mindflow.app.data.remote.IntelligenceApi
import com.mindflow.app.data.remote.MemoryApi
import com.mindflow.app.data.remote.MessageApi
import com.mindflow.app.data.remote.MindFlowApis
import com.mindflow.app.data.remote.TokenStore
import com.mindflow.app.data.remote.dto.AgentApprovalDecisionRequest
import com.mindflow.app.data.remote.dto.AgentApprovalDto
import com.mindflow.app.data.remote.dto.AgentApprovalRejectRequest
import com.mindflow.app.data.remote.dto.AgentEventDto
import com.mindflow.app.data.remote.dto.AgentGrantRevokeRequest
import com.mindflow.app.data.remote.dto.AgentKillSwitchRequest
import com.mindflow.app.data.remote.dto.AgentOverviewDto
import com.mindflow.app.data.remote.dto.AgentPlanDto
import com.mindflow.app.data.remote.dto.AgentPlanResponseDto
import com.mindflow.app.data.remote.dto.AgentPlanVersionDto
import com.mindflow.app.data.remote.dto.AgentPolicyDto
import com.mindflow.app.data.remote.dto.AgentPolicyUpdateRequest
import com.mindflow.app.data.remote.dto.AgentRunActionRequest
import com.mindflow.app.data.remote.dto.AgentRunCreateRequest
import com.mindflow.app.data.remote.dto.AgentRunDetailDto
import com.mindflow.app.data.remote.dto.AgentRunDto
import com.mindflow.app.data.remote.dto.AgentStepDto
import com.mindflow.app.data.remote.dto.AgentToolDefinitionDto
import com.mindflow.app.data.remote.dto.AgentToolGrantCreateRequest
import com.mindflow.app.data.remote.dto.AgentToolGrantDto
import com.mindflow.app.data.remote.dto.AgentToolGrantUpdateRequest
import com.mindflow.app.data.remote.dto.Page
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.delay
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withTimeout
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.ResponseBody.Companion.toResponseBody
import retrofit2.HttpException
import retrofit2.Response
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import java.lang.reflect.Proxy

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34], application = Application::class)
class AgentRepositoryTest {

    private class FakeAgentApi : AgentApi {
        var overview = AgentOverviewDto(
            policy = AgentPolicyDto(version = 2, autonomy_mode = "supervised"),
            active_runs = 1,
            completed_runs = 3,
            waiting_approvals = 1,
            recent_runs = listOf(AgentRunDto(id = 1, goal = "整理项目", status = "running")),
        )
        var policy = AgentPolicyDto(version = 2, autonomy_mode = "supervised")
        val runs = mutableListOf(AgentRunDto(id = 1, goal = "整理项目", status = "running"))
        val details = mutableMapOf(
            1L to AgentRunDetailDto(id = 1, goal = "整理项目", status = "running", plan_version = 1)
        )
        val plans = mutableMapOf<Long, AgentPlanResponseDto>()
        val events = mutableMapOf<Long, List<AgentEventDto>>()
        val approvalList = mutableListOf(
            AgentApprovalDto(
                id = 11,
                agent_run_id = 1,
                agent_step_id = 5,
                tool_name = "task.create",
                operation_summary = "创建任务",
                risk_level = "L2",
                reason = "需要审批",
                input_hash = "abc",
                status = "pending",
            )
        )
        val tools = listOf(
            AgentToolDefinitionDto(
                id = 1,
                tool_name = "project.get",
                display_name = "读取项目",
                description = "读取项目详情",
                category = "project",
                risk_level = "L0",
            ),
            AgentToolDefinitionDto(
                id = 2,
                tool_name = "task.create",
                display_name = "创建任务",
                description = "创建任务",
                category = "task",
                risk_level = "L2",
            ),
        )
        val grants = mutableListOf<AgentToolGrantDto>()
        var createRunCalls = 0
        var lastCreateRequest: AgentRunCreateRequest? = null
        var createRunGate: CompletableDeferred<Unit>? = null
        var failNext: Exception? = null
        var lastGrantCreate: AgentToolGrantCreateRequest? = null
        var lastPolicyUpdate: AgentPolicyUpdateRequest? = null
        var lastKillSwitch: AgentKillSwitchRequest? = null
        var lastRejectReason: String? = null
        var now = 100L

        private fun maybeFail() {
            failNext?.let {
                failNext = null
                throw it
            }
        }

        override suspend fun overview(): AgentOverviewDto {
            maybeFail()
            return overview
        }

        override suspend fun runs(status: String?, pageSize: Int): Page<AgentRunDto> {
            maybeFail()
            return Page(count = runs.size, results = runs.toList())
        }

        override suspend fun createRun(
            body: AgentRunCreateRequest,
            idempotencyKey: String?,
        ): AgentRunDetailDto {
            createRunCalls += 1
            lastCreateRequest = body
            createRunGate?.await()
            maybeFail()
            now += 1
            val detail = AgentRunDetailDto(
                id = now,
                goal = body.goal,
                status = "queued",
                autonomy_mode = body.autonomy_mode ?: "supervised",
            )
            details[detail.id] = detail
            runs.add(0, AgentRunDto(id = detail.id, goal = detail.goal, status = detail.status))
            if (idempotencyKey == null) throw IllegalArgumentException("missing idempotency")
            return detail
        }

        override suspend fun runDetail(runId: Long): AgentRunDetailDto {
            maybeFail()
            return details[runId] ?: error("missing run $runId")
        }

        override suspend fun cancelRun(runId: Long, body: AgentRunActionRequest): AgentRunDetailDto {
            maybeFail()
            val updated = (details[runId] ?: error("missing")).copy(status = "cancelled")
            details[runId] = updated
            return updated
        }

        override suspend fun pauseRun(runId: Long, body: AgentRunActionRequest): AgentRunDetailDto {
            maybeFail()
            val updated = (details[runId] ?: error("missing")).copy(status = "paused")
            details[runId] = updated
            return updated
        }

        override suspend fun resumeRun(runId: Long, body: AgentRunActionRequest): AgentRunDetailDto {
            maybeFail()
            val updated = (details[runId] ?: error("missing")).copy(status = "running")
            details[runId] = updated
            return updated
        }

        override suspend fun replanRun(runId: Long, body: AgentRunActionRequest): AgentRunDetailDto {
            maybeFail()
            val updated = (details[runId] ?: error("missing")).copy(status = "planning")
            details[runId] = updated
            return updated
        }

        override suspend fun plan(runId: Long, version: Int?): AgentPlanResponseDto {
            maybeFail()
            return plans[runId] ?: AgentPlanResponseDto(run_id = runId)
        }

        override suspend fun events(
            runId: Long,
            afterSequence: Int?,
            pageSize: Int,
        ): Page<AgentEventDto> = Page(results = events[runId].orEmpty())

        override suspend fun approvals(status: String?, runId: Long?, pageSize: Int): Page<AgentApprovalDto> {
            maybeFail()
            return Page(results = approvalList.toList())
        }

        override suspend fun approvalDetail(id: Long): AgentApprovalDto = approvalList.first { it.id == id }

        override suspend fun approve(
            id: Long,
            body: AgentApprovalDecisionRequest,
        ): AgentApprovalDto {
            maybeFail()
            val idx = approvalList.indexOfFirst { it.id == id }
            val updated = approvalList[idx].copy(status = "approved")
            approvalList[idx] = updated
            return updated
        }

        override suspend fun reject(
            id: Long,
            body: AgentApprovalRejectRequest,
        ): AgentApprovalDto {
            maybeFail()
            lastRejectReason = body.reason
            val idx = approvalList.indexOfFirst { it.id == id }
            val updated = approvalList[idx].copy(status = "rejected", rejection_reason = body.reason.orEmpty())
            approvalList[idx] = updated
            return updated
        }

        override suspend fun tools(pageSize: Int): Page<AgentToolDefinitionDto> = Page(results = tools)

        override suspend fun grants(pageSize: Int): Page<AgentToolGrantDto> = Page(results = grants.toList())

        override suspend fun createGrant(body: AgentToolGrantCreateRequest): AgentToolGrantDto {
            maybeFail()
            lastGrantCreate = body
            val created = AgentToolGrantDto(
                id = 21,
                tool_definition_id = tools.first { it.tool_name == body.tool_name }.id,
                tool_name = body.tool_name.orEmpty(),
                allowed_projects = body.allowed_projects,
                allowed_workspaces = body.allowed_workspaces,
                max_risk_level = body.max_risk_level,
                approval_mode = body.approval_mode,
            )
            grants.add(created)
            return created
        }

        override suspend fun updateGrant(grantId: Long, body: AgentToolGrantUpdateRequest): AgentToolGrantDto {
            maybeFail()
            val idx = grants.indexOfFirst { it.id == grantId }
            val updated = grants[idx].copy(
                enabled = body.enabled ?: grants[idx].enabled,
                allowed_projects = body.allowed_projects ?: grants[idx].allowed_projects,
                allowed_workspaces = body.allowed_workspaces ?: grants[idx].allowed_workspaces,
                max_risk_level = body.max_risk_level ?: grants[idx].max_risk_level,
                approval_mode = body.approval_mode ?: grants[idx].approval_mode,
            )
            grants[idx] = updated
            return updated
        }

        override suspend fun revokeGrant(grantId: Long, body: AgentGrantRevokeRequest): AgentToolGrantDto {
            maybeFail()
            val idx = grants.indexOfFirst { it.id == grantId }
            val updated = grants[idx].copy(enabled = false, revoked_at = "2026-12-15T00:00:00Z")
            grants[idx] = updated
            return updated
        }

        override suspend fun policy(): AgentPolicyDto = policy

        override suspend fun updatePolicy(body: AgentPolicyUpdateRequest): AgentPolicyDto {
            maybeFail()
            lastPolicyUpdate = body
            policy = policy.copy(
                version = policy.version + 1,
                autonomy_mode = body.autonomy_mode ?: policy.autonomy_mode,
                max_tool_calls = body.max_tool_calls ?: policy.max_tool_calls,
                kill_switch = policy.kill_switch,
            )
            return policy
        }

        override suspend fun killSwitch(body: AgentKillSwitchRequest): AgentPolicyDto {
            maybeFail()
            lastKillSwitch = body
            policy = policy.copy(kill_switch = body.enabled, version = policy.version + 1)
            return policy
        }
    }

    private fun unusedApi(clazz: Class<*>): Any =
        Proxy.newProxyInstance(clazz.classLoader, arrayOf(clazz)) { proxy, method, _ ->
            when (method.name) {
                "toString" -> "unused:${clazz.simpleName}"
                "hashCode" -> System.identityHashCode(proxy)
                "equals" -> false
                else -> error("unused ${clazz.simpleName}.${method.name}")
            }
        }

    private fun repository(api: FakeAgentApi): AgentRepository {
        val context = ApplicationProvider.getApplicationContext<Application>()
        val apis = MindFlowApis(
            auth = unusedApi(AuthApi::class.java) as AuthApi,
            ai = unusedApi(AiApi::class.java) as AiApi,
            memory = unusedApi(MemoryApi::class.java) as MemoryApi,
            messages = unusedApi(MessageApi::class.java) as MessageApi,
            intelligence = unusedApi(IntelligenceApi::class.java) as IntelligenceApi,
            tokenStore = TokenStore(context),
            agent = api,
        )
        return AgentRepository(apis)
    }

    private fun awaitState(repo: AgentRepository, condition: (AgentUiState) -> Boolean) = runBlocking {
        withTimeout(3_000) {
            while (!condition(repo.state.value)) delay(10)
        }
    }

    @Test
    fun `refresh loads overview policy runs approvals tools and grants`() = runBlocking {
        val api = FakeAgentApi()
        val repo = repository(api)
        repo.refresh()
        awaitState(repo) { it.overview != null && !it.loading && !it.refreshing }
        val state = repo.state.value
        assertEquals(1, state.overview?.active_runs)
        assertEquals(2, state.policy?.version)
        assertEquals(1, state.runs.size)
        assertEquals(1, state.approvals.size)
        assertEquals(2, state.tools.size)
        assertNull(state.error)
    }

    @Test
    fun `refresh error surfaces error and retry succeeds`() = runBlocking {
        val api = FakeAgentApi()
        api.failNext = RuntimeException("network down")
        val repo = repository(api)
        repo.refresh()
        awaitState(repo) { it.error != null && !it.loading && !it.refreshing }
        assertTrue(repo.state.value.error!!.contains("网络") || repo.state.value.error!!.contains("失败") || repo.state.value.error != null)
        repo.refresh()
        awaitState(repo) { it.overview != null && it.error == null && !it.loading }
        assertNotNull(repo.state.value.overview)
    }

    @Test
    fun `create run validates goal and loads detail plan events with idempotency key`() = runBlocking {
        val api = FakeAgentApi()
        val repo = repository(api)
        repo.createRun("   ", "supervised")
        assertEquals(0, api.createRunCalls)
        assertNotNull(repo.state.value.error)

        api.plans[101] = AgentPlanResponseDto(
            run_id = 101,
            active = AgentPlanDto(
                id = 1,
                version = 1,
                goal_summary = "整理项目",
                steps = listOf(AgentStepDto(id = 1, step_key = "s1", title = "读取", tool_name = "project.get")),
            ),
            versions = listOf(AgentPlanVersionDto(id = 1, version = 1)),
        )
        api.events[101] = listOf(AgentEventDto(id = 1, event_type = "run_created", sequence = 1))
        repo.createRun("整理项目", "supervised")
        awaitState(repo) { it.selectedRun?.id == 101L && !it.loading && it.actionInFlight == null }
        val state = repo.state.value
        assertEquals("整理项目", api.lastCreateRequest?.goal)
        assertEquals("supervised", api.lastCreateRequest?.autonomy_mode)
        assertEquals(1, state.selectedPlan?.active?.steps?.size)
        assertEquals(1, state.events.size)
        assertTrue(state.message!!.contains("101"))
    }

    @Test
    fun `duplicate create submission is blocked while in flight`() = runBlocking {
        val api = FakeAgentApi()
        val gate = CompletableDeferred<Unit>()
        api.createRunGate = gate
        val repo = repository(api)
        repo.createRun("目标一", "assist")
        awaitState(repo) { it.actionInFlight == "create_run" }
        repo.createRun("目标二", "assist")
        assertEquals(1, api.createRunCalls)
        gate.complete(Unit)
        awaitState(repo) { it.actionInFlight == null }
        assertEquals(1, api.createRunCalls)
        assertEquals("目标一", api.lastCreateRequest?.goal)
    }

    @Test
    fun `run actions select run and update selected detail`() = runBlocking {
        val api = FakeAgentApi()
        val repo = repository(api)
        repo.refresh()
        awaitState(repo) { !it.loading && it.overview != null }
        repo.selectRun(1)
        awaitState(repo) { it.selectedRun?.id == 1L && !it.detailLoading }
        repo.pauseRun(1)
        awaitState(repo) { it.selectedRun?.status == "paused" && it.actionInFlight == null }
        repo.resumeRun(1)
        awaitState(repo) { it.selectedRun?.status == "running" && it.actionInFlight == null }
        repo.replanRun(1)
        awaitState(repo) { it.selectedRun?.status == "planning" && it.actionInFlight == null }
        repo.cancelRun(1, "用户取消")
        awaitState(repo) { it.selectedRun?.status == "cancelled" && it.actionInFlight == null }
    }

    @Test
    fun `approve and reject are guarded and refresh approvals`() = runBlocking {
        val api = FakeAgentApi()
        val repo = repository(api)
        repo.refresh()
        awaitState(repo) { !it.loading && it.overview != null }
        repo.approve(11, "同意")
        awaitState(repo) { it.actionInFlight == null && it.approvals.firstOrNull()?.status == "approved" }
        assertTrue(repo.state.value.message!!.contains("批准"))

        api.approvalList[0] = api.approvalList[0].copy(id = 12, status = "pending")
        repo.reject(12, "不需要")
        awaitState(repo) { it.actionInFlight == null && it.approvals.any { a -> a.id == 12L && a.status == "rejected" } }
        assertEquals("不需要", api.lastRejectReason)
    }

    @Test
    fun `grant create update revoke and policy kill switch actions`() = runBlocking {
        val api = FakeAgentApi()
        val repo = repository(api)
        repo.refresh()
        awaitState(repo) { !it.loading && it.overview != null }
        repo.createGrant("project.get", listOf(3L), listOf("demo"), "L1", "inherit")
        awaitState(repo) { it.actionInFlight == null && it.grants.any { g -> g.tool_name == "project.get" } }
        assertEquals(listOf(3L), api.lastGrantCreate?.allowed_projects)
        assertEquals(listOf("demo"), api.lastGrantCreate?.allowed_workspaces)

        val grantId = repo.state.value.grants.first().id
        repo.updateGrant(grantId, enabled = false, projects = listOf(3L, 4L))
        awaitState(repo) { it.actionInFlight == null && it.grants.first().enabled == false }
        assertEquals(listOf(3L, 4L), repo.state.value.grants.first().allowed_projects)

        repo.revokeGrant(grantId, "撤销")
        awaitState(repo) { it.actionInFlight == null && it.grants.first().revoked_at != null }
        assertFalse(repo.state.value.grants.first().enabled)

        repo.savePolicy(AgentPolicyUpdateRequest(autonomy_mode = "autonomous", max_tool_calls = 9))
        awaitState(repo) { it.actionInFlight == null && it.policy?.autonomy_mode == "autonomous" }
        assertEquals(9, repo.state.value.policy?.max_tool_calls)

        repo.setKillSwitch(true, "紧急")
        awaitState(repo) { it.actionInFlight == null && it.policy?.kill_switch == true }
        assertEquals(true, api.lastKillSwitch?.enabled)
        assertEquals("紧急", api.lastKillSwitch?.reason)
    }

    @Test
    fun `401 token expired maps server error message`() = runBlocking {
        val api = FakeAgentApi()
        api.failNext = HttpException(
            Response.error<Any>(
                401,
                """{"error":{"code":"AUTH_TOKEN_EXPIRED","message":"登录已过期，请重新登录"}}"""
                    .toResponseBody("application/json".toMediaType()),
            )
        )
        val repo = repository(api)
        repo.refresh()
        awaitState(repo) { it.error != null && !it.loading && !it.refreshing }
        assertTrue(repo.state.value.error!!.contains("登录已过期"))
    }

    @Test
    fun `network failure on action surfaces error without clearing existing data`() = runBlocking {
        val api = FakeAgentApi()
        val repo = repository(api)
        repo.refresh()
        awaitState(repo) { !it.loading && it.overview != null }
        api.failNext = RuntimeException("timeout")
        repo.setKillSwitch(true)
        awaitState(repo) { it.actionInFlight == null && it.error != null }
        assertNotNull(repo.state.value.overview)
        repo.clearMessage()
        assertNull(repo.state.value.error)
    }
}
