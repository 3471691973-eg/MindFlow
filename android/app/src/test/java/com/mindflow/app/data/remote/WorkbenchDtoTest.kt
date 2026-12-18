package com.mindflow.app.data.remote

import com.mindflow.app.data.remote.dto.AnalysisStatusDto
import com.mindflow.app.data.remote.dto.BackendTaskDto
import com.mindflow.app.data.remote.dto.ProjectCreateRequest
import com.mindflow.app.data.remote.dto.TaskCandidateAcceptResponse
import com.mindflow.app.data.remote.dto.TaskCreateRequest
import com.mindflow.app.data.remote.dto.TaskEvidenceResponseDto
import com.mindflow.app.data.remote.dto.WorkbenchOverviewDto
import com.mindflow.app.util.WorkbenchFormat
import kotlinx.serialization.json.Json
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class WorkbenchDtoTest {

    private val json = Json {
        ignoreUnknownKeys = true
        explicitNulls = false
    }

    @Test
    fun `workbench overview parses summaries insights candidates projects and runs`() {
        val payload = """
            {
              "window": {"from": "2026-12-13T00:00:00Z", "to": "2026-12-14T10:00:00Z"},
              "summaries": {
                "insights": [
                  {"id": 1, "kind": "summary", "title": "会话摘要", "content": "项目初版推进中", "confidence": 0.8, "confidence_level": "high", "evidence": [
                    {"id": 11, "evidence_role": "primary", "position": 0, "message": {
                      "id": 101, "source": "dingtalk", "conversation_id": "cid-1",
                      "conversation_title": "项目群", "sender_name": "张三",
                      "content": "周三前提交", "received_at": "2026-12-14T09:00:00Z"
                    }}
                  ]}
                ],
                "conversations": [
                  {"id": 5, "source": "dingtalk", "conversation_id": "cid-1", "summary": "项目群摘要", "context_version": 2}
                ]
              },
              "important": [
                {"id": 2, "kind": "deadline", "title": "项目初版提交", "content": "周三之前", "confidence": 0.91, "confidence_level": "high", "project": {"id": 7, "name": "Aurora 支付平台"}, "project_id": 7}
              ],
              "risk": [
                {"id": 3, "kind": "risk", "title": "前端联调未完成", "severity": "medium", "confidence": 0.6, "confidence_level": "medium"}
              ],
              "task_candidates": [
                {
                  "id": 8, "action": "create", "status": "pending", "title": "整理说明文档",
                  "description": "准备提交材料", "assignee_type": "unassigned",
                  "due_expression": "明天", "due_precision": "relative", "priority": "medium",
                  "confidence": 0.72, "confidence_level": "medium", "evidence_count": 1,
                  "project": {"id": 7, "name": "Aurora 支付平台"},
                  "project_status": "suggested",
                  "evidence": [
                    {"id": 12, "message": {"id": 102, "source": "dingtalk", "content": "老师补充说明文档", "sender_name": "老师", "conversation_title": "项目群", "received_at": "2026-12-14T09:05:00Z"}}
                  ]
                }
              ],
              "projects": [
                {"id": 7, "name": "Aurora 支付平台", "status": "active", "keywords": ["退款"], "pending_insights": 1, "pending_task_candidates": 1}
              ],
              "analysis_runs": [
                {"id": 21, "source": "dingtalk", "conversation_id": "cid-1", "trigger": "ingest", "status": "succeeded", "message_count": 3, "attempts": 1, "max_attempts": 3}
              ],
              "counts": {"important": 1, "risks": 1, "task_candidates": 1, "summaries": 1}
            }
        """.trimIndent()

        val overview = json.decodeFromString(WorkbenchOverviewDto.serializer(), payload)
        assertEquals("2026-12-14T10:00:00Z", overview.window.to)
        assertEquals(1, overview.summaries.insights.size)
        assertEquals(101L, overview.summaries.insights[0].evidence[0].message.id)
        assertEquals("项目群", overview.summaries.conversations[0].conversation_title.ifBlank { "项目群" })
        assertEquals("deadline", overview.important[0].kind)
        assertEquals("Aurora 支付平台", overview.important[0].project?.name)
        assertEquals(8L, overview.task_candidates[0].id)
        assertEquals(1, overview.task_candidates[0].evidence.size)
        assertEquals("老师补充说明文档", overview.task_candidates[0].evidence[0].message.content)
        assertEquals("succeeded", overview.analysis_runs[0].status)
        assertEquals(1, overview.counts.task_candidates)
    }

    @Test
    fun `analysis status and accept response parse`() {
        val statusJson = """
            {
              "context": {"id": 3, "source": "dingtalk", "conversation_id": "cid-1", "analysis_enabled": true, "pending_message_count": 0},
              "latest_run": {"id": 9, "conversation_id": "cid-1", "status": "failed", "error_code": "AI_TIMEOUT", "error_message": "超时", "attempts": 3, "max_attempts": 3},
              "recent_runs": [{"id": 9, "conversation_id": "cid-1", "status": "failed"}]
            }
        """.trimIndent()
        val status = json.decodeFromString(AnalysisStatusDto.serializer(), statusJson)
        assertEquals("cid-1", status.context.conversation_id)
        assertEquals("failed", status.latest_run?.status)
        assertEquals("AI_TIMEOUT", status.latest_run?.error_code)

        val acceptJson = """
            {
              "candidate": {"id": 8, "action": "create", "status": "accepted", "title": "整理说明文档"},
              "task": {"id": 300, "title": "整理说明文档", "status": "todo", "source": "ai_extraction", "ai_generated": true}
            }
        """.trimIndent()
        val response = json.decodeFromString(TaskCandidateAcceptResponse.serializer(), acceptJson)
        assertEquals("accepted", response.candidate.status)
        assertEquals(300L, response.task.id)
        assertEquals("ai_extraction", response.task.source)
    }

    @Test
    fun `backend task evidence and project task fields parse`() {
        val taskJson = """
            {
              "id": 300, "title": "提交退款说明文档", "description": "说明文档",
              "status": "todo", "priority": "medium", "due_at": null,
              "due_expression": "明天", "due_precision": "relative",
              "assignee_type": "current_user", "assignee_name": null,
              "project_id": 7, "project_name": "Aurora 支付平台",
              "source": "ai_extraction", "source_message_id": 101,
              "ai_generated": true, "confidence": 0.8,
              "completed_at": null, "created_at": "2026-12-15T09:00:00Z",
              "updated_at": "2026-12-15T09:00:00Z"
            }
        """.trimIndent()
        val task = json.decodeFromString(BackendTaskDto.serializer(), taskJson)
        assertEquals("Aurora 支付平台", task.project_name)
        assertTrue(task.ai_generated)
        assertEquals(101L, task.source_message_id)

        val evidenceJson = """
            {
              "task_id": 300,
              "messages": [
                {"id": 101, "source": "dingtalk", "conversation_id": "cid-1",
                 "conversation_title": "项目群", "sender_name": "老师",
                 "content": "明天提交退款说明文档", "received_at": "2026-12-14T09:00:00Z"}
              ]
            }
        """.trimIndent()
        val evidence = json.decodeFromString(TaskEvidenceResponseDto.serializer(), evidenceJson)
        assertEquals(300L, evidence.task_id)
        assertEquals(1, evidence.messages.size)
        assertEquals("老师", evidence.messages[0].sender_name)

        val createJson = json.encodeToString(
            TaskCreateRequest.serializer(),
            TaskCreateRequest(title = "新任务", priority = "high", due_expression = "周五"),
        )
        assertTrue(createJson.contains("新任务"))
        val projectJson = json.encodeToString(
            ProjectCreateRequest.serializer(),
            ProjectCreateRequest(name = "项目 A", keywords = listOf("退款", "支付")),
        )
        assertTrue(projectJson.contains("退款"))
    }

    @Test
    fun `workbench formatting helpers cover labels and duplicate action guard`() {
        assertEquals("等待分析", WorkbenchFormat.analysisStatusLabel("pending"))
        assertEquals("正在分析", WorkbenchFormat.analysisStatusLabel("processing"))
        assertEquals("分析成功", WorkbenchFormat.analysisStatusLabel("succeeded"))
        assertEquals("等待重试", WorkbenchFormat.analysisStatusLabel("retry_waiting"))
        assertEquals("分析失败", WorkbenchFormat.analysisStatusLabel("failed"))
        assertEquals("新建任务", WorkbenchFormat.candidateActionLabel("create"))
        assertEquals("更新任务", WorkbenchFormat.candidateActionLabel("update"))
        assertEquals("标记完成", WorkbenchFormat.candidateActionLabel("complete"))
        assertEquals("取消任务", WorkbenchFormat.candidateActionLabel("cancel"))
        assertEquals("高可信", WorkbenchFormat.confidenceLabel("high"))
        assertEquals("指派给我", WorkbenchFormat.assigneeLabel("current_user", null))
        assertTrue(WorkbenchFormat.assigneeLabel("other", "李四").contains("李四"))
        assertTrue(WorkbenchFormat.canActOnCandidate("pending"))
        assertFalse(WorkbenchFormat.canActOnCandidate("ignored"))
        assertTrue(WorkbenchFormat.shouldIgnoreDuplicateAction(8L, 8L))
        assertFalse(WorkbenchFormat.shouldIgnoreDuplicateAction(8L, 9L))
        assertFalse(WorkbenchFormat.shouldIgnoreDuplicateAction(null, 9L))
        assertEquals("未明确时间", WorkbenchFormat.dueLabel("", null))
        assertEquals("进行中", WorkbenchFormat.projectStatusLabel("active"))
        assertEquals("已归档", WorkbenchFormat.projectStatusLabel("archived"))
        assertEquals("已完成", WorkbenchFormat.taskStatusLabel("done"))
        assertEquals("已取消", WorkbenchFormat.taskStatusLabel("cancelled"))
    }
}
