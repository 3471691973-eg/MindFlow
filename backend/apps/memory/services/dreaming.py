"""Incremental Dreaming: long-term memory maintenance.

Guarantees:
  * one effective run per user (partial unique index on pending/running);
  * the cursor advances only after every message in the batch succeeds;
  * a crash/failure leaves the cursor unchanged; re-running is idempotent
    because operations use stable idempotency keys;
  * one user's failure never stops other users.
"""

from __future__ import annotations

import logging
from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.common import error_codes
from apps.common.exceptions import AppError
from apps.memory.models import (
    MemoryDreamingRun,
    MemoryDreamingState,
)
from apps.memory.services import dream_executor
from apps.memory.services import settings as memory_settings
from apps.memory.services import write as write_service
from apps.memory.services.dream_input import collect_new_messages

logger = logging.getLogger(__name__)


def _get_state(user) -> MemoryDreamingState:
    state, _ = MemoryDreamingState.objects.get_or_create(user=user)
    return state


def enqueue_run(user, *, trigger: str = MemoryDreamingRun.Trigger.MANUAL) -> MemoryDreamingRun:
    mode = memory_settings.get_mode(user)
    if mode == "off":
        raise AppError(
            code=error_codes.MEMORY_DISABLED,
            message="长期记忆已关闭，不能执行 Dreaming",
            status=409,
        )
    if mode == "readonly":
        raise AppError(
            code=error_codes.MEMORY_READONLY,
            message="长期记忆处于只读模式，不能执行 Dreaming",
            status=409,
        )
    if not memory_settings.effective(user).dreaming_enabled:
        raise AppError(
            code=error_codes.MEMORY_DREAMING_DISABLED,
            message="该用户的 Dreaming 已关闭",
            status=409,
        )

    state = _get_state(user)
    if MemoryDreamingRun.objects.filter(
        user=user,
        status__in=[MemoryDreamingRun.Status.PENDING, MemoryDreamingRun.Status.RUNNING],
    ).exists():
        raise AppError(
            code=error_codes.MEMORY_DREAMING_RUNNING,
            message="该用户已有 Dreaming 在排队或运行中",
            status=409,
        )
    try:
        return MemoryDreamingRun.objects.create(
            user=user,
            status=MemoryDreamingRun.Status.PENDING,
            trigger=trigger,
            cursor_from=state.last_message_id,
        )
    except IntegrityError as exc:
        raise AppError(
            code=error_codes.MEMORY_DREAMING_RUNNING,
            message="该用户已有 Dreaming 在排队或运行中",
            status=409,
        ) from exc


def recover_stale_runs(*, now=None) -> int:
    current = now or timezone.now()
    cutoff = current - timedelta(minutes=settings.MEMORY_DREAMING_STALE_MINUTES)
    return MemoryDreamingRun.objects.filter(
        status=MemoryDreamingRun.Status.RUNNING,
        updated_at__lt=cutoff,
    ).update(
        status=MemoryDreamingRun.Status.FAILED,
        error_code="WORKER_TIMEOUT",
        finished_at=current,
        updated_at=current,
    )


def claim_pending_run() -> MemoryDreamingRun | None:
    with transaction.atomic():
        run = (
            MemoryDreamingRun.objects.select_for_update(skip_locked=True)
            .filter(status=MemoryDreamingRun.Status.PENDING)
            .order_by("created_at", "id")
            .first()
        )
        if run is None:
            return None
        run.status = MemoryDreamingRun.Status.RUNNING
        run.started_at = timezone.now()
        run.save(update_fields=["status", "started_at", "updated_at"])
        return run


def execute_run(run: MemoryDreamingRun, *, llm_client=None) -> MemoryDreamingRun:
    stats = {
        "messages": 0,
        "candidates": 0,
        "operations": 0,
        "succeeded": 0,
        "failed": 0,
        "skipped": 0,
        "expired": 0,
        "deduped": 0,
    }
    user = run.user
    state = _get_state(user)
    messages = collect_new_messages(
        user, state, limit=settings.MEMORY_DREAMING_MAX_MESSAGES
    )
    stats["messages"] = len(messages)

    last_message = None
    failure_code = ""
    for message in messages:
        try:
            dream_executor.plan_and_execute(
                user, message, llm_client=llm_client, stats=stats
            )
        except Exception as exc:  # noqa: BLE001 - one bad message must not corrupt the cursor
            failure_code = getattr(exc, "code", exc.__class__.__name__)
            logger.warning(
                "memory_dreaming_message_failed run_id=%s message_id=%s error=%s",
                run.id,
                message.id,
                failure_code,
            )
            stats["failed"] += 1
            break
        last_message = message

    if not failure_code and stats.get("failed", 0) > 0:
        # A failed operation is retried by the operations worker, but the cursor
        # must not advance until this batch is fully applied.
        failure_code = "OPERATION_FAILED"

    if not failure_code:
        try:
            dream_executor.expire_due(user, stats=stats)
            dream_executor.dedupe(user, stats=stats)
        except Exception as exc:  # noqa: BLE001 - maintenance is best-effort
            logger.warning(
                "memory_dreaming_maintenance_failed: %s", exc.__class__.__name__
            )

        if last_message is not None:
            state.last_message_id = last_message.id
            state.last_message_created_at = last_message.created_at
        state.last_run_at = timezone.now()
        state.save(
            update_fields=[
                "last_message_id",
                "last_message_created_at",
                "last_run_at",
                "updated_at",
            ]
        )
        if stats["operations"] or stats["expired"] or stats["deduped"]:
            write_service.rebuild_profile(user, reason="dreaming")

    run.counts = stats
    run.cursor_to = state.last_message_id if not failure_code else run.cursor_from
    run.finished_at = timezone.now()
    if failure_code:
        run.status = MemoryDreamingRun.Status.FAILED
        run.error_code = failure_code[:50]
    else:
        run.status = MemoryDreamingRun.Status.SUCCEEDED
        run.error_code = ""
    run.save(
        update_fields=[
            "counts",
            "cursor_to",
            "status",
            "error_code",
            "finished_at",
            "updated_at",
        ]
    )
    return run


def run_for_user(user, *, trigger: str = MemoryDreamingRun.Trigger.MANUAL, llm_client=None):
    run = enqueue_run(user, trigger=trigger)
    with transaction.atomic():
        run = MemoryDreamingRun.objects.select_for_update().get(pk=run.pk)
        run.status = MemoryDreamingRun.Status.RUNNING
        run.started_at = timezone.now()
        run.save(update_fields=["status", "started_at", "updated_at"])
    return execute_run(run, llm_client=llm_client)


def process_pending_runs(*, limit: int | None = None, llm_client=None) -> dict:
    counters = {"claimed": 0, "succeeded": 0, "failed": 0}
    recover_stale_runs()
    batch_limit = limit or settings.MEMORY_DREAMING_BATCH_USERS
    while counters["claimed"] < batch_limit:
        run = claim_pending_run()
        if run is None:
            break
        counters["claimed"] += 1
        try:
            execute_run(run, llm_client=llm_client)
        except Exception as exc:  # noqa: BLE001 - isolate per user
            logger.warning("memory_dreaming_run_failed run_id=%s: %s", run.id, exc.__class__.__name__)
            MemoryDreamingRun.objects.filter(pk=run.pk).update(
                status=MemoryDreamingRun.Status.FAILED,
                error_code=exc.__class__.__name__[:50],
                finished_at=timezone.now(),
            )
        run.refresh_from_db()
        if run.status == MemoryDreamingRun.Status.SUCCEEDED:
            counters["succeeded"] += 1
        else:
            counters["failed"] += 1
    return counters


def enqueue_scheduled_runs(*, limit: int | None = None) -> int:
    """Enqueue runs for users who have unprocessed completed user messages."""
    from django.contrib.auth import get_user_model
    from apps.ai.models import Message
    from apps.memory.models import MemoryDreamingState

    User = get_user_model()
    batch_limit = limit or settings.MEMORY_DREAMING_BATCH_USERS
    candidates = (
        User.objects.filter(ai_messages__role=Message.Role.USER, ai_messages__status=Message.Status.COMPLETED)
        .distinct()
        .order_by("id")[:batch_limit]
    )
    created = 0
    for user in candidates:
        state = MemoryDreamingState.objects.filter(user=user).first()
        cursor = state.last_message_id if state else None
        has_new = Message.objects.filter(
            user=user,
            role=Message.Role.USER,
            status=Message.Status.COMPLETED,
            conversation__deleted_at__isnull=True,
        )
        if cursor:
            has_new = has_new.filter(id__gt=cursor)
        if not has_new.exists():
            continue
        try:
            enqueue_run(user, trigger=MemoryDreamingRun.Trigger.SCHEDULED)
            created += 1
        except AppError:
            continue
    return created
