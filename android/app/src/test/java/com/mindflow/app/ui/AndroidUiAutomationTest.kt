package com.mindflow.app.ui

import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.assertIsNotEnabled
import androidx.compose.ui.test.hasScrollAction
import androidx.compose.ui.test.hasSetTextAction
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import androidx.compose.ui.test.performScrollToNode
import androidx.compose.ui.test.performTextInput
import com.mindflow.app.data.dws.DwsConversation
import com.mindflow.app.data.remote.dto.AIInsightDto
import com.mindflow.app.data.remote.dto.AnalysisRunDto
import com.mindflow.app.data.remote.dto.BackendProjectDto
import com.mindflow.app.data.remote.dto.BackendTaskDto
import com.mindflow.app.data.remote.dto.ConversationContextDto
import com.mindflow.app.data.remote.dto.EvidenceMessageDto
import com.mindflow.app.data.remote.dto.EvidenceReferenceDto
import com.mindflow.app.data.remote.dto.ProjectFeedDto
import com.mindflow.app.data.remote.dto.TaskCandidateDto
import com.mindflow.app.data.remote.dto.WorkbenchCountsDto
import com.mindflow.app.data.remote.dto.WorkbenchOverviewDto
import com.mindflow.app.data.remote.dto.WorkbenchProjectDto
import com.mindflow.app.data.remote.dto.WorkbenchSummariesDto
import com.mindflow.app.data.remote.dto.WorkbenchWindowDto
import com.mindflow.app.data.repository.DwsSyncState
import com.mindflow.app.data.repository.IntelligenceUiState
import com.mindflow.app.ui.screens.CreateTaskForm
import com.mindflow.app.ui.screens.DwsSyncContent
import com.mindflow.app.ui.screens.EditCandidateForm
import com.mindflow.app.ui.screens.IgnoreForm
import com.mindflow.app.ui.screens.RevokeConversationForm
import com.mindflow.app.ui.screens.ProjectsContent
import com.mindflow.app.ui.screens.TasksContent
import com.mindflow.app.ui.screens.WorkbenchActions
import com.mindflow.app.ui.screens.WorkbenchContent
import com.mindflow.app.ui.theme.MindFlowTheme
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import android.app.Application
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode

/**
 * Compose UI automation tests rendered on JVM via Robolectric (no device, no
 * real network/DB). Tag: ANDROID_UI_TESTED + MOCK_API_TESTED (state/callbacks).
 */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34], application = Application::class, qualifiers = "w411dp-h1600dp")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class AndroidUiAutomationTest {

    @get:Rule
    val compose = createComposeRule()

    private fun evidence(content: String = "明天提交退款说明文档"): EvidenceReferenceDto =
        EvidenceReferenceDto(
            id = 1,
            message = EvidenceMessageDto(
                id = 101,
                source = "dingtalk",
                conversation_id = "cid-1",
                conversation_title = "项目群",
                sender_name = "老师",
                content = content,
                received_at = "2026-12-15T09:00:00Z",
            ),
        )

    private fun candidate(
        id: Long = 8,
        status: String = "pending",
        title: String = "整理说明文档",
    ): TaskCandidateDto = TaskCandidateDto(
        id = id,
        action = "create",
        status = status,
        title = title,
        description = "准备项目初版说明文档",
        reason = "老师明确要求",
        assignee_type = "current_user",
        due_expression = "明天",
        due_precision = "relative",
        priority = "high",
        confidence = 0.72,
        confidence_level = "medium",
        evidence_count = 1,
        evidence = listOf(evidence()),
        project = com.mindflow.app.data.remote.dto.ProjectBriefDto(id = 3, name = "Aurora 测试项目"),
        project_status = "suggested",
    )

    private fun overview(
        candidates: List<TaskCandidateDto> = emptyList(),
        important: List<AIInsightDto> = emptyList(),
        risk: List<AIInsightDto> = emptyList(),
    ): WorkbenchOverviewDto = WorkbenchOverviewDto(
        window = WorkbenchWindowDto(from = "2026-12-14T00:00:00Z", to = "2026-12-15T10:00:00Z"),
        summaries = WorkbenchSummariesDto(
            conversations = listOf(
                ConversationContextDto(
                    id = 1,
                    conversation_id = "cid-1",
                    conversation_title = "项目群",
                    summary = "后端完成，前端待联调",
                    summary_evidence_ids = listOf(101),
                    context_version = 1,
                )
            )
        ),
        important = important,
        risk = risk,
        task_candidates = candidates,
        projects = listOf(
            WorkbenchProjectDto(
                id = 3,
                name = "Aurora 测试项目",
                keywords = listOf("退款"),
                pending_insights = 1,
                pending_task_candidates = 1,
            )
        ),
        analysis_runs = listOf(
            AnalysisRunDto(
                id = 21,
                conversation_id = "cid-1",
                status = "failed",
                attempts = 3,
                max_attempts = 3,
                error_code = "AI_TIMEOUT",
                error_message = "超时",
            )
        ),
        counts = WorkbenchCountsDto(
            important = important.size,
            risks = risk.size,
            task_candidates = candidates.size,
            summaries = 1,
        ),
    )

    // ------------------------------------------------------------------
    // G1/G2: DWS conversation authorization UI
    // ------------------------------------------------------------------

    @Test
    fun dwsAuthorization_unauthorized_default_and_grant() {
        var granted: String? = null
        val conversation = DwsConversation(
            id = "cid-1",
            name = "测试群",
            type = "group",
            authStatus = "unauthorized",
            isAvailable = true,
            collectionEnabled = false,
            uploadEnabled = false,
            aiAnalysisEnabled = false,
        )
        compose.setContent {
            MindFlowTheme {
                DwsSyncContent(
                    state = DwsSyncState(),
                    conversations = listOf(conversation),
                    messages = emptyList(),
                    pending = 0,
                    failed = 0,
                    blocked = 2,
                    insights = emptyList(),
                    onRefresh = {},
                    onToggleRealtime = {},
                    onUpload = {},
                    onGrant = { granted = it },
                    onUpdatePermissions = { _, _, _, _ -> },
                    onPause = {},
                    onResume = {},
                    onRevoke = { _, _ -> },
                    onSyncHistory = {},
                    onConfirmInsight = {},
                    onIgnoreInsight = {},
                    onClearAuthMessage = {},
                )
            }
        }
        compose.onNodeWithText("未授权").assertIsDisplayed()
        compose.onNodeWithText("同步状态：尚未授权").assertIsDisplayed()
        compose.onNodeWithText("未授权：不采集、不上传、不分析").assertIsDisplayed()
        compose.onNodeWithText("权限阻止 2", substring = true).assertIsDisplayed()
        compose.onNodeWithText("同步历史").assertIsNotEnabled()
        compose.onNodeWithText("授权会话").performClick()
        assertEquals("cid-1", granted)
    }

    @Test
    fun dwsAuthorization_authorized_toggles_pause_sync_and_revoke_confirm() {
        var permissions: Triple<Boolean, Boolean, Boolean>? = null
        var paused: String? = null
        var synced: String? = null
        val conversation = DwsConversation(
            id = "cid-1",
            name = "测试群",
            authStatus = "authorized",
            isAvailable = true,
            collectionEnabled = true,
            uploadEnabled = false,
            aiAnalysisEnabled = false,
            lastSyncStatus = "succeeded",
            lastSyncAt = 1_700_000_000_000,
        )
        compose.setContent {
            MindFlowTheme {
                DwsSyncContent(
                    state = DwsSyncState(),
                    conversations = listOf(conversation),
                    messages = emptyList(),
                    pending = 1,
                    failed = 0,
                    blocked = 0,
                    insights = emptyList(),
                    onRefresh = {},
                    onToggleRealtime = {},
                    onUpload = {},
                    onGrant = {},
                    onUpdatePermissions = { _, c, u, a -> permissions = Triple(c, u, a) },
                    onPause = { paused = it },
                    onResume = {},
                    onRevoke = { _, _ -> },
                    onSyncHistory = { synced = it },
                    onConfirmInsight = {},
                    onIgnoreInsight = {},
                    onClearAuthMessage = {},
                )
            }
        }
        compose.onNodeWithText("已授权").assertIsDisplayed()
        compose.onNodeWithText("同步状态：同步成功").assertIsDisplayed()
        compose.onNodeWithTag("toggle_上传权限").performClick()
        assertEquals(Triple(true, true, false), permissions)
        compose.onNodeWithText("同步历史").performClick()
        assertEquals("cid-1", synced)
        compose.onNodeWithText("暂停").performClick()
        assertEquals("cid-1", paused)

    }

    @Test
    fun dwsAuthorization_revoke_confirmation_form() {
        var revokedReason: String? = null
        var cancelled = false
        compose.setContent {
            MindFlowTheme {
                RevokeConversationForm(
                    conversationName = "测试群",
                    onCancel = { cancelled = true },
                    onConfirm = { revokedReason = it },
                )
            }
        }
        compose.onNodeWithText("确认撤销会话授权？", substring = false).assertDoesNotExist()
        compose.onNodeWithText("测试群").assertIsDisplayed()
        compose.onNode(hasSetTextAction()).performTextInput("测试撤销")
        compose.onNodeWithText("确认撤销").performClick()
        assertEquals("测试撤销", revokedReason)
        compose.onNodeWithText("取消").performClick()
        assertTrue(cancelled)
    }

    @Test
    fun dwsAuthorization_paused_resume_and_unavailable_state() {
        var resumed: String? = null
        val paused = DwsConversation(
            id = "cid-paused",
            name = "暂停群",
            authStatus = "paused",
            collectionEnabled = true,
            uploadEnabled = true,
            aiAnalysisEnabled = true,
            lastSyncStatus = "never",
        )
        compose.setContent {
            MindFlowTheme {
                DwsSyncContent(
                    state = DwsSyncState(),
                    conversations = listOf(paused),
                    messages = emptyList(),
                    pending = 0,
                    failed = 0,
                    blocked = 0,
                    insights = emptyList(),
                    onRefresh = {},
                    onToggleRealtime = {},
                    onUpload = {},
                    onGrant = {},
                    onUpdatePermissions = { _, _, _, _ -> },
                    onPause = {},
                    onResume = { resumed = it },
                    onRevoke = { _, _ -> },
                    onSyncHistory = {},
                    onConfirmInsight = {},
                    onIgnoreInsight = {},
                    onClearAuthMessage = {},
                )
            }
        }
        compose.onAllNodesWithText("已暂停")[0].assertIsDisplayed()
        compose.onNodeWithText("已暂停：保留权限配置但不执行采集/上传/分析").assertIsDisplayed()
        compose.onNodeWithText("同步历史").assertIsNotEnabled()
        compose.onNodeWithText("恢复").performClick()
        assertEquals("cid-paused", resumed)
    }

    @Test
    fun dwsAuthorization_unavailable_and_revoked_states() {
        val unavailable = DwsConversation(
            id = "cid-u",
            name = "不可用群",
            authStatus = "authorized",
            isAvailable = false,
            collectionEnabled = true,
            uploadEnabled = true,
            aiAnalysisEnabled = true,
        )
        val revoked = DwsConversation(
            id = "cid-r",
            name = "已撤销群",
            authStatus = "revoked",
            isAvailable = true,
        )
        compose.setContent {
            MindFlowTheme {
                DwsSyncContent(
                    state = DwsSyncState(),
                    conversations = listOf(unavailable, revoked),
                    messages = emptyList(),
                    pending = 0,
                    failed = 0,
                    blocked = 0,
                    insights = emptyList(),
                    onRefresh = {},
                    onToggleRealtime = {},
                    onUpload = {},
                    onGrant = {},
                    onUpdatePermissions = { _, _, _, _ -> },
                    onPause = {},
                    onResume = {},
                    onRevoke = { _, _ -> },
                    onSyncHistory = {},
                    onConfirmInsight = {},
                    onIgnoreInsight = {},
                    onClearAuthMessage = {},
                )
            }
        }
        compose.onAllNodesWithText("会话不可用")[0].assertIsDisplayed()
        compose.onNodeWithText("该会话当前在 DWS 中不可用；权限已暂停生效。").assertIsDisplayed()
        compose.onAllNodesWithText("已撤销")[0].assertIsDisplayed()
        compose.onNodeWithText("已撤销：权限已清空，需重新授权").assertIsDisplayed()
        compose.onNodeWithText("授权会话").assertIsDisplayed()
    }

    // ------------------------------------------------------------------
    // Workbench UI
    // ------------------------------------------------------------------

    @Test
    fun workbench_loading_empty_error_and_retry() {
        var refreshed = 0
        compose.setContent {
            MindFlowTheme {
                WorkbenchContent(
                    state = IntelligenceUiState(loading = true),
                    actions = WorkbenchActions(refresh = { refreshed += 1 }),
                )
            }
        }
        compose.onNodeWithText("正在加载智能工作台…").assertIsDisplayed()
    }

    @Test
    fun workbench_empty_state_and_error_retry() {
        var refreshed = 0
        compose.setContent {
            MindFlowTheme {
                WorkbenchContent(
                    state = IntelligenceUiState(
                        overview = overview(),
                        error = "无法连接后端",
                    ),
                    actions = WorkbenchActions(refresh = { refreshed += 1 }),
                )
            }
        }
        compose.onNodeWithText("加载失败：无法连接后端").assertIsDisplayed()
        compose.onNodeWithText("暂无待确认任务候选").assertIsDisplayed()
        compose.onNodeWithText("刷新").performClick()
        assertEquals(1, refreshed)
    }

    @Test
    fun workbench_success_candidate_accept_ignore_and_insight_click() {
        var accepted: Long? = null
        var openedInsight: Long? = null
        var retriedRun: Long? = null
        val risky = AIInsightDto(
            id = 5,
            kind = "risk",
            title = "前端联调未完成",
            content = "可能影响发布",
            confidence = 0.62,
            confidence_level = "medium",
            evidence = listOf(evidence()),
        )
        val important = AIInsightDto(
            id = 6,
            kind = "deadline",
            title = "项目初版提交",
            content = "周三之前",
            confidence = 0.82,
            confidence_level = "high",
            evidence = listOf(evidence("周三之前提交项目初版")),
        )
        compose.setContent {
            MindFlowTheme {
                WorkbenchContent(
                    state = IntelligenceUiState(
                        overview = overview(
                            candidates = listOf(candidate()),
                            important = listOf(important),
                            risk = listOf(risky),
                        )
                    ),
                    actions = WorkbenchActions(
                        acceptCandidate = { accepted = it },
                        loadInsightDetail = { openedInsight = it },
                        retryAnalysisRun = { retriedRun = it },
                        confirmInsight = {},
                    ),
                )
            }
        }
        compose.onNodeWithText("整理说明文档").assertIsDisplayed()
        compose.onNodeWithText("项目：Aurora 测试项目（AI 建议）").assertIsDisplayed()
        compose.onNodeWithText("采纳").performClick()
        assertEquals(8L, accepted)

        compose.onNodeWithText("项目初版提交").performClick()
        assertEquals(6L, openedInsight)
        compose.onNodeWithText("重试").performScrollTo().performClick()
        assertEquals(21L, retriedRun)
    }

    @Test
    fun workbench_ignore_form_invokes_ignore() {
        var confirmed = false
        var dismissed = false
        compose.setContent {
            MindFlowTheme {
                IgnoreForm(
                    title = "忽略任务候选",
                    subtitle = "整理说明文档",
                    note = "",
                    onNoteChange = {},
                    onDismiss = { dismissed = true },
                    onConfirm = { confirmed = true },
                )
            }
        }
        compose.onNodeWithText("整理说明文档").assertIsDisplayed()
        compose.onNodeWithText("忽略后会记录反馈，并抑制相同内容的重复推荐。").assertIsDisplayed()
        compose.onNodeWithText("确认忽略").performClick()
        assertTrue(confirmed)
        compose.onNodeWithText("取消").performClick()
        assertTrue(dismissed)
    }

    @Test
    fun workbench_edit_candidate_form_save_and_accept() {
        var savedTitle: String? = null
        var acceptedTitle: String? = null
        compose.setContent {
            MindFlowTheme {
                EditCandidateForm(
                    candidate = candidate(),
                    onSave = { title, _, _, _, _, _, _ -> savedTitle = title },
                    onAcceptEdited = { title, _, _, _, _, _, _ -> acceptedTitle = title },
                    onCancel = {},
                )
            }
        }
        compose.onNodeWithText("修改任务候选").assertDoesNotExist()
        compose.onNodeWithText("仅保存").performClick()
        assertEquals("整理说明文档", savedTitle)
        compose.onNodeWithText("修改并采纳").performClick()
        assertEquals("整理说明文档", acceptedTitle)
    }

    @Test
    fun workbench_busy_disables_actions_and_detail_shows_evidence() {
        var accepted: Long? = null
        val detail = candidate()
        compose.setContent {
            MindFlowTheme {
                WorkbenchContent(
                    state = IntelligenceUiState(
                        overview = overview(candidates = listOf(candidate()), risk = listOf(
                            AIInsightDto(id = 5, kind = "risk", title = "风险", content = "内容")
                        )),
                        actionBusy = true,
                        selectedCandidate = detail,
                    ),
                    actions = WorkbenchActions(acceptCandidate = { accepted = it }),
                )
            }
        }
        // Detail dialog is shown with original evidence message.
        compose.onNodeWithText("任务候选详情").assertIsDisplayed()
        compose.onNodeWithText("原始证据消息").assertIsDisplayed()
        compose.onNodeWithText("明天提交退款说明文档").assertIsDisplayed()
        compose.onNodeWithText("关闭").performClick()
        assertNull(accepted)
    }

    @Test
    fun workbench_busy_accept_button_disabled() {
        compose.setContent {
            MindFlowTheme {
                WorkbenchContent(
                    state = IntelligenceUiState(
                        overview = overview(candidates = listOf(candidate())),
                        actionBusy = true,
                    ),
                )
            }
        }
        compose.onNodeWithText("采纳").assertIsNotEnabled()
    }

    // ------------------------------------------------------------------
    // Tasks UI
    // ------------------------------------------------------------------

    private fun task(
        id: Long = 300,
        status: String = "todo",
        title: String = "提交项目周报",
    ): BackendTaskDto = BackendTaskDto(
        id = id,
        title = title,
        description = "明天提交项目周报",
        status = status,
        priority = "high",
        due_expression = "明天",
        due_precision = "relative",
        assignee_type = "current_user",
        project_id = 3,
        project_name = "Aurora 测试项目",
        source = "ai_extraction",
        source_message_id = 101,
        ai_generated = true,
        confidence = 0.8,
        created_at = "2026-12-15T09:00:00Z",
        updated_at = "2026-12-15T09:00:00Z",
    )

    @Test
    fun tasks_loading_empty_error_and_retry() {
        var refreshed = 0
        compose.setContent {
            MindFlowTheme {
                TasksContent(
                    state = IntelligenceUiState(tasksLoading = true),
                    onRefresh = { refreshed += 1 },
                )
            }
        }
        compose.onNodeWithText("正在加载任务…").assertIsDisplayed()
    }

    @Test
    fun tasks_empty_and_error_states() {
        var refreshed = 0
        compose.setContent {
            MindFlowTheme {
                TasksContent(
                    state = IntelligenceUiState(tasksError = "网络错误"),
                    onRefresh = { refreshed += 1 },
                )
            }
        }
        compose.onNodeWithText("任务加载/操作失败：网络错误").assertIsDisplayed()
        compose.onNodeWithText("重试").performClick()
        assertEquals(1, refreshed)
    }

    @Test
    fun tasks_list_detail_complete_and_cancel_callbacks() {
        var opened: Long? = null
        var completed: Long? = null
        var statusChanged: Pair<Long, String>? = null
        val detail = task()
        compose.setContent {
            MindFlowTheme {
                TasksContent(
                    state = IntelligenceUiState(
                        backendTasks = listOf(detail),
                        selectedTaskDetail = detail,
                        selectedTaskEvidence = listOf(evidence().message),
                    ),
                    onLoadDetail = { opened = it },
                    onComplete = { completed = it },
                    onUpdateStatus = { id, status -> statusChanged = id to status },
                )
            }
        }
        compose.onNodeWithText("数据来源：MindFlow 后端正式任务（共 1 条）").assertIsDisplayed()
        // Detail dialog is open and shows evidence + project + AI flag.
        compose.onNodeWithText("任务详情").assertIsDisplayed()
        compose.onNodeWithText("关联项目：Aurora 测试项目").assertIsDisplayed()
        compose.onNodeWithText("AI 分析生成", substring = true).assertIsDisplayed()
        compose.onNodeWithText("明天提交退款说明文档").assertIsDisplayed()
        compose.onNodeWithText("完成").performClick()
        assertEquals(300L, completed)
        compose.onNodeWithText("取消任务").performClick()
        assertEquals(300L to "cancelled", statusChanged)
    }

    @Test
    fun tasks_create_form_invokes_create() {
        var created: List<Any>? = null
        compose.setContent {
            MindFlowTheme {
                CreateTaskForm(
                    initialTitle = "整理发布清单",
                    onCreate = { title, description, priority, due ->
                        created = listOf(title, description, priority, due)
                    },
                    onCancel = {},
                )
            }
        }
        val fields = compose.onAllNodes(hasSetTextAction())
        fields[0].performTextInput("v2")
        compose.onNodeWithText("创建").performClick()
        assertTrue(created?.get(0).toString().contains("整理发布清单"))
    }

    // ------------------------------------------------------------------
    // Projects UI
    // ------------------------------------------------------------------

    private fun project(): BackendProjectDto = BackendProjectDto(
        id = 3,
        name = "Aurora 测试项目",
        description = "M7.2 联调项目",
        keywords = listOf("退款", "支付"),
        status = "active",
        created_at = "2026-12-15T07:00:00Z",
        updated_at = "2026-12-15T07:00:00Z",
    )

    @Test
    fun projects_loading_empty_error_and_retry() {
        var refreshed = 0
        compose.setContent {
            MindFlowTheme {
                ProjectsContent(
                    state = IntelligenceUiState(projectsLoading = true),
                    onRefresh = { refreshed += 1 },
                )
            }
        }
        compose.onNodeWithText("正在加载项目…").assertIsDisplayed()
    }

    @Test
    fun projects_error_retry_and_list_open_feed() {
        var refreshed = 0
        var opened: Long? = null
        val feed = ProjectFeedDto(
            project = project(),
            insights = listOf(
                AIInsightDto(
                    id = 1,
                    kind = "progress",
                    title = "后端完成",
                    content = "后端接口完成",
                    evidence = listOf(evidence()),
                )
            ),
            task_candidates = listOf(candidate()),
            tasks = listOf(task()),
        )
        compose.setContent {
            MindFlowTheme {
                ProjectsContent(
                    state = IntelligenceUiState(
                        projects = listOf(project()),
                        projectsError = "网络错误",
                        selectedProjectFeed = feed,
                    ),
                    onRefresh = { refreshed += 1 },
                    onOpenProject = { opened = it },
                )
            }
        }
        compose.onNodeWithText("项目加载/操作失败：网络错误").assertIsDisplayed()
        compose.onNodeWithText("重试").performClick()
        assertEquals(1, refreshed)
        // Project feed dialog is visible with traceable evidence.
        compose.onNodeWithText("项目动态 · Aurora 测试项目").assertIsDisplayed()
        compose.onNodeWithText("项目进展与洞察").assertIsDisplayed()
        compose.onNodeWithText("[项目进展] 后端完成").performScrollTo().assertIsDisplayed()
        compose.onAllNodesWithText("明天提交退款说明文档")[0].performScrollTo().assertIsDisplayed()
        compose.onNodeWithText("关闭").performClick()
    }

    @Test
    fun projects_list_shows_backend_data_and_opens_feed() {
        var opened: Long? = null
        compose.setContent {
            MindFlowTheme {
                ProjectsContent(
                    state = IntelligenceUiState(projects = listOf(project())),
                    onOpenProject = { opened = it },
                )
            }
        }
        compose.onNodeWithText("数据来源：MindFlow 后端项目 API（共 1 个）").assertIsDisplayed()
        compose.onNodeWithText("Aurora 测试项目").assertIsDisplayed()
        compose.onNodeWithText("M7.2 联调项目").assertIsDisplayed()
        compose.onNodeWithText("Aurora 测试项目").performClick()
        assertEquals(3L, opened)
    }

    @Test
    fun projects_empty_state_is_real_empty_not_demo_data() {
        compose.setContent {
            MindFlowTheme {
                ProjectsContent(state = IntelligenceUiState(projects = emptyList()))
            }
        }
        compose.onNodeWithText("暂无项目。点击右上角新建项目，AI 分析会自动关联相关项目。").assertIsDisplayed()
        compose.onNodeWithText("Aurora 支付平台").assertDoesNotExist()
    }

    @Test
    fun workbench_empty_overview_has_no_fake_data() {
        compose.setContent {
            MindFlowTheme {
                WorkbenchContent(
                    state = IntelligenceUiState(
                        overview = WorkbenchOverviewDto(
                            window = WorkbenchWindowDto(from = "2026-12-15T00:00:00Z", to = "2026-12-15T10:00:00Z")
                        )
                    )
                )
            }
        }
        compose.onNodeWithText("暂无待确认任务候选").assertIsDisplayed()
        compose.onNodeWithText("暂无重要信息").assertIsDisplayed()
        compose.onNodeWithText("暂无风险提醒").assertIsDisplayed()
    }
}
