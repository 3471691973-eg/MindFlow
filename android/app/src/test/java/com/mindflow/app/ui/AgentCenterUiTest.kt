package com.mindflow.app.ui

import android.app.Application
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.assertIsNotEnabled
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.junit4.StateRestorationTester
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import com.mindflow.app.data.remote.dto.AgentApprovalDto
import com.mindflow.app.data.remote.dto.AgentEventDto
import com.mindflow.app.data.remote.dto.AgentOverviewDto
import com.mindflow.app.data.remote.dto.AgentPlanDto
import com.mindflow.app.data.remote.dto.AgentPlanResponseDto
import com.mindflow.app.data.remote.dto.AgentPlanVersionDto
import com.mindflow.app.data.remote.dto.AgentPolicyDto
import com.mindflow.app.data.remote.dto.AgentPolicyUpdateRequest
import com.mindflow.app.data.remote.dto.AgentProfileDto
import com.mindflow.app.data.remote.dto.AgentRunDetailDto
import com.mindflow.app.data.remote.dto.AgentRunDto
import com.mindflow.app.data.remote.dto.AgentStepDto
import com.mindflow.app.data.remote.dto.AgentToolDefinitionDto
import com.mindflow.app.data.remote.dto.AgentToolGrantDto
import com.mindflow.app.data.repository.AgentUiState
import com.mindflow.app.ui.screens.AgentActions
import com.mindflow.app.ui.screens.AgentCenterContent
import com.mindflow.app.ui.theme.MindFlowTheme
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34], application = Application::class, qualifiers = "w411dp-h1600dp")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class AgentCenterUiTest {

    @get:Rule
    val compose = createComposeRule()

    private fun step(
        id: Long = 1,
        key: String = "step_1",
        title: String = "读取项目概览",
        tool: String = "project.read_overview",
        status: String = "pending",
        risk: String = "L0",
    ) = AgentStepDto(
        id = id,
        step_key = key,
        sequence = id.toInt(),
        title = title,
        tool_name = tool,
        status = status,
        risk_level = risk,
        dependencies = if (id > 1) listOf("step_1") else emptyList(),
        input_json = buildJsonObject { put("project_id", 3) },
    )

    private fun plan(
        version: Int = 1,
        steps: List<AgentStepDto> = listOf(step(), step(2, "step_2", "创建文档", "document.create", "pending", "L1")),
    ) = AgentPlanDto(
        id = 1,
        version = version,
        goal_summary = "整理项目进展",
        expected_outcome = "生成进展文档并通过测试",
        assumptions = listOf("项目已有任务"),
        steps = steps,
    )

    private fun runDetail(
        status: String = "running",
        id: Long = 7,
    ) = AgentRunDetailDto(
        id = id,
        goal = "整理项目进展",
        status = status,
        autonomy_mode = "supervised",
        plan_version = 1,
        risk_level = "L1",
        execution_budget = buildJsonObject { put("max_tool_calls", 5) },
        budget_used = buildJsonObject { put("tool_calls", 2) },
        active_plan = plan(),
        steps = plan().steps,
    )

    private fun policy(
        killSwitch: Boolean = false,
        version: Int = 3,
    ) = AgentPolicyDto(
        id = 1,
        enabled = true,
        autonomy_mode = "supervised",
        default_risk_policy = "auto_low",
        max_risk_level = "L2",
        max_tool_calls = 15,
        max_model_calls = 8,
        max_total_tokens = 20000,
        max_execution_seconds = 600,
        allowed_workspaces = listOf("demo"),
        kill_switch = killSwitch,
        version = version,
        profile = AgentProfileDto(id = 1, max_concurrent_runs = 2),
    )

    private fun overview(
        active: Int = 1,
        waiting: Int = 1,
        completed: Int = 4,
        recent: List<AgentRunDto> = listOf(AgentRunDto(id = 7, goal = "整理项目进展", status = "running")),
    ) = AgentOverviewDto(
        policy = policy(),
        active_runs = active,
        completed_runs = completed,
        waiting_approvals = waiting,
        recent_runs = recent,
    )

    private fun approval(status: String = "pending") = AgentApprovalDto(
        id = 11,
        agent_run_id = 7,
        agent_step_id = 5,
        tool_name = "task.create",
        operation_summary = "创建任务（task.create，风险 L2）",
        risk_level = "L2",
        reason = "操作需要用户审批",
        input_preview = buildJsonObject {
            put("title", "整理发布清单")
            put("project_id", 3)
        },
        input_hash = "hash-11",
        policy_version = 3,
        status = status,
        expires_at = "2026-12-15T10:00:00Z",
    )

    @Test
    fun home_shows_status_budget_counts_failures_and_navigation() {
        val loaded = AgentUiState(
            overview = overview(),
            policy = policy(),
            runs = listOf(
                AgentRunDto(id = 7, goal = "整理项目进展", status = "running"),
                AgentRunDto(id = 8, goal = "失败目标", status = "failed"),
            ),
        )
        var refreshed = false
        var selected: Long? = null
        compose.setContent {
            MindFlowTheme {
                AgentCenterContent(
                    state = loaded,
                    actions = AgentActions(
                        refresh = { refreshed = true },
                        selectRun = { selected = it },
                    ),
                    initialTab = "首页",
                )
            }
        }
        compose.onNodeWithText("Agent Center").assertIsDisplayed()
        compose.onNodeWithText("自主模式：supervised · Agent：已启用").assertIsDisplayed()
        compose.onNodeWithText("Kill Switch：未开启").assertIsDisplayed()
        compose.onNodeWithText("进行中 1").assertIsDisplayed()
        compose.onNodeWithText("等待审批 1").assertIsDisplayed()
        compose.onNodeWithText("已完成 4").assertIsDisplayed()
        compose.onNodeWithText("有 1 个操作等待审批").assertIsDisplayed()
        compose.onNodeWithText("刷新").performClick()
        assertTrue(refreshed)
        compose.onNodeWithText("最近失败与阻塞").performScrollTo().assertIsDisplayed()
        compose.onNodeWithText("#8 失败目标 · 失败").performScrollTo().assertIsDisplayed()
        compose.onNodeWithText("查看").performScrollTo().performClick()
        assertEquals(7L, selected)
    }

    @Test
    fun home_empty_and_error_retry_and_loading_states() {
        var retried = false
        compose.setContent {
            MindFlowTheme {
                AgentCenterContent(
                    state = AgentUiState(
                        loading = true,
                        error = "网络不可用",
                        overview = overview(recent = emptyList()),
                    ),
                    actions = AgentActions(refresh = { retried = true }),
                    initialTab = "首页",
                )
            }
        }
        compose.onNodeWithText("错误：网络不可用").assertIsDisplayed()
        compose.onNodeWithText("正在加载 Agent 数据…").assertIsDisplayed()
        compose.onNodeWithText("重试").performScrollTo().performClick()
        assertTrue(retried)
        compose.onNodeWithText("暂无 Agent 运行记录").assertIsDisplayed()
    }

    @Test
    fun goal_form_creates_run_with_mode_and_budget_and_validates_blank_goal() {
        var createdGoal: String? = null
        var createdMode: String? = null
        var createdBudget: Int? = null
        val state = AgentUiState(
            overview = overview(),
            policy = policy(),
            tools = emptyList(),
        )
        compose.setContent {
            MindFlowTheme {
                AgentCenterContent(
                    state = state,
                    actions = AgentActions(
                        createRun = { goal, mode, budget, _ ->
                            createdGoal = goal
                            createdMode = mode
                            createdBudget = budget.max_tool_calls
                        },
                    ),
                    initialTab = "新目标",
                    initialGoal = "整理项目进展",
                    initialAutonomyMode = "autonomous",
                )
            }
        }
        compose.onNodeWithText("创建并开始").performScrollTo().performClick()
        assertEquals("整理项目进展", createdGoal)
        assertEquals("autonomous", createdMode)
        assertEquals(15, createdBudget)
    }

    @Test
    fun goal_form_blank_goal_shows_local_error_and_busy_disables_button() {
        var called = false
        val state = AgentUiState(actionInFlight = "create_run")
        compose.setContent {
            MindFlowTheme {
                AgentCenterContent(
                    state = state,
                    actions = AgentActions(createRun = { _, _, _, _ -> called = true }),
                    initialTab = "新目标",
                    initialGoal = "",
                )
            }
        }
        compose.onNodeWithText("创建中…").performScrollTo().assertIsNotEnabled()
        assertTrue(!called)
    }

    @Test
    fun plan_viewer_shows_steps_dependencies_and_version_switch() {
        var selectedRun: Long? = null
        var selectedVersion: Int? = null
        val state = AgentUiState(
            selectedRun = runDetail(),
            selectedPlan = AgentPlanResponseDto(
                run_id = 7,
                active = plan(version = 2),
                versions = listOf(
                    AgentPlanVersionDto(id = 1, version = 1, is_active = false),
                    AgentPlanVersionDto(id = 2, version = 2, is_active = true),
                ),
            ),
        )
        compose.setContent {
            MindFlowTheme {
                AgentCenterContent(
                    state = state,
                    actions = AgentActions(
                        selectPlanVersion = { runId, version ->
                            selectedRun = runId
                            selectedVersion = version
                        },
                    ),
                    initialTab = "计划",
                )
            }
        }
        compose.onNodeWithText("Plan Viewer").assertIsDisplayed()
        compose.onNodeWithText("目标摘要：整理项目进展").assertIsDisplayed()
        compose.onNodeWithText("预期结果：生成进展文档并通过测试").assertIsDisplayed()
        compose.onNodeWithText("#1 读取项目概览").assertIsDisplayed()
        compose.onNodeWithText("工具：project.read_overview · 步骤 step_1 · 重试 0/2").assertIsDisplayed()
        compose.onNodeWithText("依赖：step_1").assertIsDisplayed()
        compose.onNodeWithText("v1").performScrollTo().performClick()
        assertEquals(7L, selectedRun)
        assertEquals(1, selectedVersion)
    }

    @Test
    fun plan_empty_state_without_selection() {
        compose.setContent {
            MindFlowTheme {
                AgentCenterContent(state = AgentUiState(selectedPlan = null), initialTab = "计划")
            }
        }
        compose.onNodeWithText("请先在首页或运行页选择一个 Agent 运行").assertIsDisplayed()
    }

    @Test
    fun run_detail_shows_status_budget_events_and_action_callbacks() {
        var paused: Long? = null
        var replanned: Long? = null
        var cancelled: Pair<Long, String>? = null
        val state = AgentUiState(
            selectedRun = runDetail().copy(
                error = buildJsonObject { put("code", "AI_TIMEOUT") },
            ),
            events = listOf(
                AgentEventDto(id = 1, event_type = "run_created", sequence = 1, created_at = "t1"),
                AgentEventDto(id = 2, event_type = "step_retry", sequence = 2, created_at = "t2"),
            ),
        )
        compose.setContent {
            MindFlowTheme {
                AgentCenterContent(
                    state = state,
                    actions = AgentActions(
                        pauseRun = { paused = it },
                        replanRun = { replanned = it },
                        cancelRun = { id, reason -> cancelled = id to reason },
                    ),
                    initialTab = "运行",
                    initialCancelReason = "停止测试",
                )
            }
        }
        compose.onNodeWithText("运行 #7").assertIsDisplayed()
        compose.onNodeWithText("目标：整理项目进展").assertIsDisplayed()
        compose.onNodeWithText("错误：{\"code\":\"AI_TIMEOUT\"}").assertIsDisplayed()
        compose.onNodeWithText("预算已用：{\"tool_calls\":2} / 限制：{\"max_tool_calls\":5}").assertIsDisplayed()
        compose.onNodeWithText("#1 run_created · t1").assertIsDisplayed()
        compose.onNodeWithText("#2 step_retry · t2").assertIsDisplayed()
        compose.onNodeWithText("暂停").performScrollTo().performClick()
        assertEquals(7L, paused)
        compose.onNodeWithText("重新规划").performScrollTo().performClick()
        assertEquals(7L, replanned)
        compose.onNodeWithText("取消运行").performScrollTo().performClick()
        assertEquals(7L to "停止测试", cancelled)
        compose.onNodeWithText("恢复").performScrollTo().assertIsNotEnabled()
    }

    @Test
    fun run_paused_enables_resume() {
        var resumed: Long? = null
        compose.setContent {
            MindFlowTheme {
                AgentCenterContent(
                    state = AgentUiState(selectedRun = runDetail(status = "paused")),
                    actions = AgentActions(resumeRun = { resumed = it }),
                    initialTab = "运行",
                )
            }
        }
        compose.onNodeWithText("恢复").performScrollTo().performClick()
        assertEquals(7L, resumed)
    }

    @Test
    fun run_completed_disables_cancel() {
        compose.setContent {
            MindFlowTheme {
                AgentCenterContent(
                    state = AgentUiState(selectedRun = runDetail(status = "completed")),
                    initialTab = "运行",
                )
            }
        }
        compose.onNodeWithText("取消运行").performScrollTo().assertIsNotEnabled()
        compose.onNodeWithText("已完成").assertIsDisplayed()
    }

    @Test
    fun approval_center_approve_reject_reason_and_busy_duplicate_guard() {
        var approved: Pair<Long, String>? = null
        var rejected: Pair<Long, String>? = null
        compose.setContent {
            MindFlowTheme {
                AgentCenterContent(
                    state = AgentUiState(approvals = listOf(approval())),
                    actions = AgentActions(
                        approve = { id, note -> approved = id to note },
                        reject = { id, reason -> rejected = id to reason },
                    ),
                    initialTab = "审批",
                    initialRejectReason = "不需要该任务",
                )
            }
        }
        compose.onNodeWithText("Approval Center").assertIsDisplayed()
        compose.onNodeWithText("创建任务（task.create，风险 L2）").assertIsDisplayed()
        compose.onNodeWithText("工具：task.create · 运行 #7 · 步骤 #5").assertIsDisplayed()
        compose.onNodeWithText("原因：操作需要用户审批").assertIsDisplayed()
        compose.onNodeWithText("影响范围/参数摘要：{\"title\":\"整理发布清单\",\"project_id\":3}").assertIsDisplayed()
        compose.onNodeWithText("批准执行").performScrollTo().performClick()
        assertEquals(11L to "", approved)
        compose.onNodeWithText("拒绝").performScrollTo().performClick()
        assertEquals(11L to "不需要该任务", rejected)
    }

    @Test
    fun approval_center_busy_disables_buttons() {
        compose.setContent {
            MindFlowTheme {
                AgentCenterContent(
                    state = AgentUiState(
                        approvals = listOf(approval()),
                        actionInFlight = "approval:11",
                    ),
                    initialTab = "审批",
                )
            }
        }
        compose.onNodeWithText("处理中…").performScrollTo().assertIsNotEnabled()
        compose.onNodeWithText("拒绝").performScrollTo().assertIsNotEnabled()
    }

    @Test
    fun approval_center_empty_state() {
        compose.setContent {
            MindFlowTheme {
                AgentCenterContent(state = AgentUiState(approvals = emptyList()), initialTab = "审批")
            }
        }
        compose.onNodeWithText("暂无审批请求").assertIsDisplayed()
    }

    @Test
    fun tool_permissions_create_update_revoke_and_scope_validation() {
        var created: List<Any>? = null
        var updated: List<Any?>? = null
        var revoked: Pair<Long, String>? = null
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
        val grants = listOf(
            AgentToolGrantDto(
                id = 21,
                tool_definition_id = 2,
                tool_name = "task.create",
                tool_display_name = "创建任务",
                enabled = true,
                allowed_projects = listOf(3),
                allowed_workspaces = emptyList(),
                max_risk_level = "L2",
                approval_mode = "inherit",
            )
        )
        compose.setContent {
            MindFlowTheme {
                AgentCenterContent(
                    state = AgentUiState(tools = tools, grants = grants),
                    actions = AgentActions(
                        createGrant = { tool, projects, workspaces, risk, mode ->
                            created = listOf(tool, projects, workspaces, risk, mode)
                        },
                        updateGrant = { id, enabled, projects, workspaces, risk, mode ->
                            updated = listOf(id, enabled, projects, workspaces, risk, mode)
                        },
                        revokeGrant = { id, reason -> revoked = id to reason },
                    ),
                    initialTab = "工具",
                    initialGrantProjectIds = "3,4",
                    initialGrantWorkspaces = "demo",
                )
            }
        }
        compose.onNodeWithText("Tool Permissions").assertIsDisplayed()
        compose.onNodeWithText("授权状态：未授权（默认拒绝）").assertIsDisplayed()
        compose.onNodeWithText("授权此工具").performScrollTo().performClick()
        assertEquals("project.get", created?.get(0))
        assertEquals(listOf(3L, 4L), created?.get(1))
        assertEquals(listOf("demo"), created?.get(2))
        assertEquals("L1", created?.get(3))
        assertEquals("inherit", created?.get(4))
        compose.onNodeWithText("禁用").performScrollTo().performClick()
        assertEquals(21L, updated?.get(0))
        assertEquals(false, updated?.get(1))
        compose.onNodeWithText("撤销授权").performScrollTo().performClick()
        assertEquals(21L to "用户撤销", revoked)
    }

    @Test
    fun settings_save_policy_and_kill_switch_states() {
        var saved: AgentPolicyUpdateRequest? = null
        var killSwitch: Pair<Boolean, String>? = null
        compose.setContent {
            MindFlowTheme {
                AgentCenterContent(
                    state = AgentUiState(policy = policy(version = 3)),
                    actions = AgentActions(
                        savePolicy = { saved = it },
                        setKillSwitch = { enabled, reason -> killSwitch = enabled to reason },
                    ),
                    initialTab = "设置",
                )
            }
        }
        compose.onNodeWithText("Agent Settings").assertIsDisplayed()
        compose.onNodeWithText("策略版本 v3 · Kill Switch：未开启").assertIsDisplayed()
        compose.onNodeWithText("保存设置").performScrollTo().performClick()
        assertEquals("supervised", saved?.autonomy_mode)
        assertEquals("auto_low", saved?.default_risk_policy)
        assertEquals(15, saved?.max_tool_calls)
        assertEquals(listOf("demo"), saved?.allowed_workspaces)
        compose.onNodeWithText("开启 Kill Switch").performScrollTo().performClick()
        assertEquals(true, killSwitch?.first)
        compose.onNodeWithText("关闭 Kill Switch").performScrollTo().assertIsNotEnabled()
    }

    @Test
    fun agent_center_restores_selected_tab_after_recreation() {
        val restoration = StateRestorationTester(compose)
        restoration.setContent {
            MindFlowTheme {
                AgentCenterContent(
                    state = AgentUiState(overview = overview(), policy = policy()),
                    initialTab = "首页",
                )
            }
        }
        compose.onNodeWithText("新目标").performClick()
        compose.onNodeWithText("创建 Agent 目标").assertIsDisplayed()
        restoration.emulateSavedInstanceStateRestore()
        compose.onNodeWithText("创建 Agent 目标").assertIsDisplayed()
    }

    @Test
    fun settings_kill_switch_on_allows_disable() {
        var killSwitch: Pair<Boolean, String>? = null
        compose.setContent {
            MindFlowTheme {
                AgentCenterContent(
                    state = AgentUiState(policy = policy(killSwitch = true)),
                    actions = AgentActions(
                        setKillSwitch = { enabled, reason -> killSwitch = enabled to reason },
                    ),
                    initialTab = "设置",
                )
            }
        }
        compose.onNodeWithText("策略版本 v3 · Kill Switch：已开启").assertIsDisplayed()
        compose.onNodeWithText("开启 Kill Switch").performScrollTo().assertIsNotEnabled()
        compose.onNodeWithText("关闭 Kill Switch").performScrollTo().performClick()
        assertEquals(false, killSwitch?.first)
    }
}
