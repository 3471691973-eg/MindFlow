package com.mindflow.app.ui.screens

import com.mindflow.app.data.model.TaskStatus

val DONE_STATUSES = setOf(
    TaskStatus.DELIVERED,
    TaskStatus.FAILED,
    TaskStatus.CANCELLED,
    TaskStatus.ARCHIVED,
)

val ACTIVE_STATUSES = setOf(
    TaskStatus.READY,
    TaskStatus.RUNNING,
    TaskStatus.VERIFYING,
)
