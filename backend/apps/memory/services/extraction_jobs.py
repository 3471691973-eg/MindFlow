"""Durable, DB-backed memory extraction jobs.

No Celery or external broker is required. A management command is the worker:
it atomically claims jobs with PostgreSQL ``FOR UPDATE SKIP LOCKED`` and
processes them one at a time. Jobs left in ``processing`` after a worker crash
are recovered after a stale timeout.
"""

from __future__ import annotations

import logging
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.memory.models import MemoryExtractionJob
from apps.memory.services.candidates import extract_from_turn

logger = logging.getLogger(__name__)


def enqueue_extraction_job(user, user_message) -> MemoryExtractionJob | None:
    if not settings.AI_MEMORY_EXTRACTION_ENABLED:
        return None
    job, _ = MemoryExtractionJob.objects.get_or_create(
        user_message=user_message,
        defaults={"user": user, "status": MemoryExtractionJob.Status.PENDING},
    )
    return job


def recover_stale_jobs(*, now=None) -> int:
    current = now or timezone.now()
    cutoff = current - timedelta(minutes=settings.MEMORY_EXTRACTION_STALE_MINUTES)
    updated = MemoryExtractionJob.objects.filter(
        status=MemoryExtractionJob.Status.PROCESSING,
        updated_at__lt=cutoff,
    ).update(
        status=MemoryExtractionJob.Status.FAILED,
        error_code="WORKER_TIMEOUT",
        updated_at=current,
    )
    if updated:
        logger.warning("memory_extraction_stale_jobs_recovered count=%s", updated)
    return updated


def claim_job() -> MemoryExtractionJob | None:
    """Claim one eligible job without blocking other workers."""
    with transaction.atomic():
        job = (
            MemoryExtractionJob.objects.select_for_update(skip_locked=True)
            .filter(
                status__in=[
                    MemoryExtractionJob.Status.PENDING,
                    MemoryExtractionJob.Status.FAILED,
                ],
                attempts__lt=settings.MEMORY_EXTRACTION_MAX_ATTEMPTS,
            )
            .order_by("created_at", "id")
            .first()
        )
        if job is None:
            return None
        job.status = MemoryExtractionJob.Status.PROCESSING
        job.attempts += 1
        job.error_code = ""
        job.save(update_fields=["status", "attempts", "error_code", "updated_at"])
        return job


def process_job(job: MemoryExtractionJob, *, llm_client=None) -> bool:
    """Process a claimed job; persist success/failure for retry visibility."""
    try:
        extract_from_turn(
            job.user,
            job.user_message,
            llm_client=llm_client,
            raise_on_error=True,
        )
    except Exception as exc:  # noqa: BLE001 - persisted failure is the contract
        code = getattr(exc, "code", "MEMORY_EXTRACTION_FAILED")
        job.status = MemoryExtractionJob.Status.FAILED
        job.error_code = str(code)[:50]
        job.save(update_fields=["status", "error_code", "updated_at"])
        logger.warning(
            "memory_extraction_job_failed job_id=%s attempts=%s error=%s",
            job.id,
            job.attempts,
            code,
        )
        return False

    job.status = MemoryExtractionJob.Status.SUCCEEDED
    job.error_code = ""
    job.save(update_fields=["status", "error_code", "updated_at"])
    return True


def process_pending_jobs(*, limit: int | None = None, llm_client=None) -> dict:
    """Process up to ``limit`` jobs; returns counters for the worker command."""
    recover_stale_jobs()
    batch_limit = limit or settings.MEMORY_EXTRACTION_BATCH_SIZE
    claimed = 0
    succeeded = 0
    failed = 0
    while claimed < batch_limit:
        job = claim_job()
        if job is None:
            break
        claimed += 1
        if process_job(job, llm_client=llm_client):
            succeeded += 1
        else:
            failed += 1
    return {"claimed": claimed, "succeeded": succeeded, "failed": failed}
