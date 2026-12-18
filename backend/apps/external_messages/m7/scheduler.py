"""Durable analysis job scheduling and worker claiming (DB-backed, no Celery)."""

from __future__ import annotations

import hashlib
from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from ..models import AnalysisRun, ConversationContext, ExternalMessage
from .preprocessing import conversation_key


def get_or_create_context(message: ExternalMessage) -> ConversationContext:
    conv_id = conversation_key(message)
    context, created = ConversationContext.objects.get_or_create(
        user=message.user,
        source=message.source,
        conversation_id=conv_id,
        defaults={
            "conversation_title": message.conversation_title or "",
            "conversation_type": message.conversation_type,
        },
    )
    update_fields = []
    if message.conversation_title and context.conversation_title != message.conversation_title:
        context.conversation_title = message.conversation_title
        update_fields.append("conversation_title")
    if message.conversation_type and context.conversation_type != message.conversation_type:
        context.conversation_type = message.conversation_type
        update_fields.append("conversation_type")
    if update_fields:
        update_fields.append("updated_at")
        context.save(update_fields=update_fields)
    return context


def _pending_queryset(user, source, conversation_id):
    queryset = ExternalMessage.objects.filter(
        user=user,
        source=source,
        deleted_at__isnull=True,
        ai_status__in=[
            ExternalMessage.AIStatus.PENDING,
            ExternalMessage.AIStatus.FAILED,
        ],
    )
    if conversation_id.startswith("__none__:"):
        queryset = queryset.filter(conversation_id__isnull=True)
    else:
        queryset = queryset.filter(conversation_id=conversation_id)
    return queryset


def _active_run(user, source, conversation_id):
    return AnalysisRun.objects.filter(
        user=user,
        source=source,
        conversation_id=conversation_id,
        status__in=AnalysisRun.ACTIVE_STATUSES,
    ).order_by("created_at").first()


def _build_idempotency_key(
    run_user_id, source_id, conversation_id, message_ids, force, version=""
):
    raw = "|".join(
        [
            str(run_user_id),
            str(source_id or ""),
            conversation_id,
            ",".join(str(i) for i in message_ids),
            "force" if force else "pending",
            version,
        ]
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:120]


def schedule_for_message(message: ExternalMessage, *, trigger: str | None = None) -> AnalysisRun | None:
    """Mark conversation pending and ensure a single active analysis run.

    Near-simultaneous messages coalesce into the same active run; no LLM call
    happens on the ingest path.
    """
    if not settings.M7_ANALYSIS_ENABLED:
        return None
    if message.deleted_at is not None:
        return None
    from .authorization import is_ai_analysis_allowed, is_conversation_source

    if is_conversation_source(message.source.kind) and not is_ai_analysis_allowed(
        message.user, message.source.kind, message.conversation_id
    ):
        return None
    context = get_or_create_context(message)
    if not context.analysis_enabled:
        return None
    now = timezone.now()
    context.pending_analysis = True
    context.pending_message_count = max(1, context.pending_message_count + 1)
    if context.last_message_at is None or message.received_at > context.last_message_at:
        context.last_message_at = message.received_at
    context.save(
        update_fields=[
            "pending_analysis",
            "pending_message_count",
            "last_message_at",
            "updated_at",
        ]
    )

    active = _active_run(message.user, message.source, context.conversation_id)
    if active is not None:
        if active.status == AnalysisRun.Status.PENDING:
            ids = list(
                _pending_queryset(message.user, message.source, context.conversation_id)
                .order_by("sent_at", "received_at", "id")
                .values_list("id", flat=True)[: settings.M7_ANALYSIS_BATCH_MESSAGES]
            )
            if ids:
                active.input_message_ids = ids
                active.from_message_id = ids[0]
                active.to_message_id = ids[-1]
                active.message_count = len(ids)
                active.save(
                    update_fields=[
                        "input_message_ids",
                        "from_message_id",
                        "to_message_id",
                        "message_count",
                        "updated_at",
                    ]
                )
        return active

    ids = list(
        _pending_queryset(message.user, message.source, context.conversation_id)
        .order_by("sent_at", "received_at", "id")
        .values_list("id", flat=True)[: settings.M7_ANALYSIS_BATCH_MESSAGES]
    )
    if not ids:
        return None
    key = _build_idempotency_key(
        message.user_id,
        message.source_id,
        context.conversation_id,
        ids,
        False,
        version=context.updated_at.isoformat() if context.updated_at else "",
    )
    existing = AnalysisRun.objects.filter(idempotency_key=key).first()
    if existing is not None:
        if existing.status in AnalysisRun.ACTIVE_STATUSES:
            return existing
        if existing.status == AnalysisRun.Status.SUCCEEDED:
            # Same message set already handled; clear pending marker.
            context.pending_analysis = False
            context.pending_message_count = 0
            context.save(
                update_fields=["pending_analysis", "pending_message_count", "updated_at"]
            )
            return existing
    from .authorization import lock_ai_analysis_allowed

    try:
        with transaction.atomic():
            if not lock_ai_analysis_allowed(
                message.user_id, message.source.kind, context.conversation_id
            ):
                return None
            run = AnalysisRun.objects.create(
                user=message.user,
                source=message.source,
                context=context,
                conversation_id=context.conversation_id,
                trigger=trigger or AnalysisRun.Trigger.INGEST,
                status=AnalysisRun.Status.PENDING,
                idempotency_key=key,
                input_message_ids=ids,
                from_message_id=ids[0] if ids else None,
                to_message_id=ids[-1] if ids else None,
                message_count=len(ids),
                context_version=context.context_version,
                max_attempts=settings.M7_ANALYSIS_MAX_ATTEMPTS,
                scheduled_at=now + timedelta(seconds=settings.M7_ANALYSIS_DEBOUNCE_SECONDS),
            )
        return run
    except IntegrityError:
        return _active_run(message.user, message.source, context.conversation_id)


def schedule_analysis(
    user,
    *,
    source_kind: str | None = None,
    conversation_id: str | None = None,
    force: bool = False,
    trigger: str = AnalysisRun.Trigger.MANUAL,
) -> list[AnalysisRun]:
    """Schedule analysis manually for one conversation or all pending ones."""
    runs: list[AnalysisRun] = []
    contexts = ConversationContext.objects.filter(user=user, analysis_enabled=True)
    if source_kind:
        contexts = contexts.filter(source__kind=source_kind)
    if conversation_id is not None:
        contexts = contexts.filter(conversation_id=conversation_id)
    from .authorization import is_ai_analysis_allowed, lock_ai_analysis_allowed

    for context in contexts.select_related("source", "user"):
        if not is_ai_analysis_allowed(
            user, context.source.kind, context.conversation_id
        ):
            continue
        active = _active_run(user, context.source, context.conversation_id)
        if active is not None:
            runs.append(active)
            continue
        ids = list(
            _pending_queryset(user, context.source, context.conversation_id)
            .order_by("sent_at", "received_at", "id")
            .values_list("id", flat=True)[: settings.M7_ANALYSIS_BATCH_MESSAGES]
        )
        if not ids and not force:
            continue
        if force and not ids:
            ids = list(
                ExternalMessage.objects.filter(
                    user=user,
                    source=context.source,
                    deleted_at__isnull=True,
                    is_recalled=False,
                )
                .order_by("-sent_at", "-received_at", "-id")
                .values_list("id", flat=True)[: settings.M7_ANALYSIS_BATCH_MESSAGES]
            )
            ids.reverse()
        if not ids:
            continue
        key = _build_idempotency_key(
            user.id,
            context.source_id,
            context.conversation_id,
            ids,
            force,
            version=context.updated_at.isoformat() if context.updated_at else "",
        )
        if not force:
            existing = AnalysisRun.objects.filter(idempotency_key=key).first()
            if existing is not None:
                if existing.status in AnalysisRun.ACTIVE_STATUSES:
                    runs.append(existing)
                continue
        else:
            # Force re-runs preserve history under a unique key.
            key = _build_idempotency_key(
                user.id,
                context.source_id,
                context.conversation_id,
                ids + [int(timezone.now().timestamp() * 1000) % 1_000_000_000],
                True,
                version=context.updated_at.isoformat() if context.updated_at else "",
            )
        try:
            with transaction.atomic():
                if not lock_ai_analysis_allowed(
                    user.id, context.source.kind, context.conversation_id
                ):
                    continue
                run = AnalysisRun.objects.create(
                    user=user,
                    source=context.source,
                    context=context,
                    conversation_id=context.conversation_id,
                    trigger=trigger,
                    status=AnalysisRun.Status.PENDING,
                    idempotency_key=key,
                    force=force,
                    input_message_ids=ids,
                    from_message_id=ids[0],
                    to_message_id=ids[-1],
                    message_count=len(ids),
                    context_version=context.context_version,
                    max_attempts=settings.M7_ANALYSIS_MAX_ATTEMPTS,
                    scheduled_at=timezone.now(),
                )
            runs.append(run)
        except IntegrityError:
            active = _active_run(user, context.source, context.conversation_id)
            if active:
                runs.append(active)
    return runs


def schedule_run_for_context(
    context: ConversationContext, *, trigger: str = "scheduled", force: bool = False
) -> AnalysisRun | None:
    from .authorization import is_ai_analysis_allowed

    if not is_ai_analysis_allowed(
        context.user, context.source.kind, context.conversation_id
    ):
        return None
    active = _active_run(context.user, context.source, context.conversation_id)
    if active is not None:
        return active
    ids = list(
        _pending_queryset(context.user, context.source, context.conversation_id)
        .order_by("sent_at", "received_at", "id")
        .values_list("id", flat=True)[: settings.M7_ANALYSIS_BATCH_MESSAGES]
    )
    if not ids:
        context.pending_analysis = False
        context.pending_message_count = 0
        context.save(
            update_fields=["pending_analysis", "pending_message_count", "updated_at"]
        )
        return None
    key = _build_idempotency_key(
        context.user_id,
        context.source_id,
        context.conversation_id,
        ids,
        force,
        version=context.updated_at.isoformat() if context.updated_at else "",
    )
    existing = AnalysisRun.objects.filter(idempotency_key=key).first()
    if existing is not None and existing.status in AnalysisRun.ACTIVE_STATUSES:
        return existing
    if existing is not None and existing.status == AnalysisRun.Status.SUCCEEDED and not force:
        return None
    from .authorization import lock_ai_analysis_allowed

    try:
        with transaction.atomic():
            if not lock_ai_analysis_allowed(
                context.user_id, context.source.kind, context.conversation_id
            ):
                return None
            return AnalysisRun.objects.create(
                user=context.user,
                source=context.source,
                context=context,
                conversation_id=context.conversation_id,
                trigger=trigger,
                status=AnalysisRun.Status.PENDING,
                idempotency_key=key,
                force=force,
                input_message_ids=ids,
                from_message_id=ids[0],
                to_message_id=ids[-1],
                message_count=len(ids),
                context_version=context.context_version,
                max_attempts=settings.M7_ANALYSIS_MAX_ATTEMPTS,
                scheduled_at=timezone.now(),
            )
    except IntegrityError:
        return _active_run(context.user, context.source, context.conversation_id)


def recover_stale_runs(now=None) -> int:
    """Return crashed `processing` runs to retry_waiting or fail them."""
    now = now or timezone.now()
    cutoff = now - timedelta(minutes=settings.M7_ANALYSIS_STALE_MINUTES)
    stale = AnalysisRun.objects.filter(
        status=AnalysisRun.Status.PROCESSING, started_at__lt=cutoff
    )
    recovered = 0
    for run in stale:
        if run.attempts >= run.max_attempts:
            run.status = AnalysisRun.Status.FAILED
            run.error_code = "ANALYSIS_STALE"
            run.error_message = "分析任务超时且达到最大重试次数"
            run.finished_at = now
        else:
            run.status = AnalysisRun.Status.RETRY_WAITING
            run.error_code = "ANALYSIS_STALE"
            run.error_message = "分析任务中断，等待重试"
            run.scheduled_at = now
        run.save(
            update_fields=[
                "status",
                "error_code",
                "error_message",
                "finished_at",
                "scheduled_at",
                "updated_at",
            ]
        )
        recovered += 1
    return recovered


def claim_next_run(now=None) -> AnalysisRun | None:
    now = now or timezone.now()
    with transaction.atomic():
        run = (
            AnalysisRun.objects.select_for_update(skip_locked=True)
            .filter(
                status__in=[AnalysisRun.Status.PENDING, AnalysisRun.Status.RETRY_WAITING]
            )
            .filter(Q(scheduled_at__isnull=True) | Q(scheduled_at__lte=now))
            .order_by("scheduled_at", "created_at", "id")
            .first()
        )
        if run is None:
            return None
        run.status = AnalysisRun.Status.PROCESSING
        run.attempts = run.attempts + 1
        run.started_at = now
        run.error_code = ""
        run.error_message = ""
        run.save(
            update_fields=[
                "status",
                "attempts",
                "started_at",
                "error_code",
                "error_message",
                "updated_at",
            ]
        )
        return run
