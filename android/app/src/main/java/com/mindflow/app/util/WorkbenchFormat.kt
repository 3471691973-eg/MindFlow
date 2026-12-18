package com.mindflow.app.util

/** Pure formatting/label helpers for the M7 workbench (JVM testable). */
object WorkbenchFormat {

    fun analysisStatusLabel(status: String): String = when (status) {
        "pending" -> "等待分析"
        "processing" -> "正在分析"
        "succeeded" -> "分析成功"
        "retry_waiting" -> "等待重试"
        "failed" -> "分析失败"
        else -> status
    }

    fun insightKindLabel(kind: String): String = when (kind) {
        "summary" -> "摘要"
        "event" -> "事件"
        "deadline" -> "截止时间"
        "notification" -> "通知"
        "decision" -> "决策"
        "progress" -> "项目进展"
        "risk" -> "风险"
        "problem" -> "问题"
        "requirement" -> "需求"
        "discussion" -> "讨论"
        "commitment" -> "承诺"
        "cancellation" -> "取消"
        "update" -> "变更"
        "conflict" -> "信息冲突"
        "project" -> "项目"
        "memory" -> "记忆"
        else -> kind
    }

    fun candidateActionLabel(action: String): String = when (action) {
        "create" -> "新建任务"
        "update" -> "更新任务"
        "complete" -> "标记完成"
        "cancel" -> "取消任务"
        else -> action
    }

    fun candidateStatusLabel(status: String): String = when (status) {
        "pending" -> "等待确认"
        "accepted" -> "已采纳"
        "edited" -> "修改后采纳"
        "ignored" -> "已忽略"
        "superseded" -> "已替换"
        else -> status
    }

    fun taskStatusLabel(status: String): String = when (status) {
        "suggested" -> "待确认"
        "todo" -> "待办"
        "doing" -> "进行中"
        "done" -> "已完成"
        "cancelled" -> "已取消"
        else -> status
    }

    fun priorityLabel(priority: String): String = when (priority) {
        "high" -> "高优先级"
        "medium" -> "普通"
        "low" -> "低优先级"
        else -> priority
    }

    fun insightStatusLabel(status: String): String = when (status) {
        "pending" -> "等待确认"
        "confirmed" -> "已确认"
        "ignored" -> "已忽略"
        "superseded" -> "已替换"
        else -> status
    }

    fun assigneeLabel(type: String, name: String?): String = when (type) {
        "current_user" -> "指派给我"
        "other" -> "负责人：${name?.takeIf { it.isNotBlank() } ?: "他人"}"
        else -> "负责人未明确"
    }

    fun confidenceLabel(level: String): String = when (level) {
        "high" -> "高可信"
        "medium" -> "中可信"
        "low" -> "低可信（仅供观察）"
        else -> level
    }

    fun dueLabel(expression: String, normalized: String?): String {
        val expr = expression.trim()
        val iso = normalized?.takeIf { it.isNotBlank() }
        return when {
            expr.isNotEmpty() && iso != null -> "$expr（$iso）"
            expr.isNotEmpty() -> expr
            iso != null -> iso
            else -> "未明确时间"
        }
    }

    fun projectStatusLabel(status: String): String = when (status) {
        "active" -> "进行中"
        "paused" -> "已暂停"
        "archived" -> "已归档"
        else -> status
    }

    fun canActOnCandidate(status: String): Boolean = status == "pending"

    /** Prevent duplicate click/request for the same candidate while an action runs. */
    fun shouldIgnoreDuplicateAction(activeActionId: Long?, candidateId: Long): Boolean =
        activeActionId != null && activeActionId == candidateId
}
