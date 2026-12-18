"""PostgreSQL DB-backed AgentJob queue with lease, heartbeat and recovery."""

from __future__ import annotations

from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from ..models import AgentJob, AgentRun


def enqueue_run_job(run: AgentRun, *, job_type: str = "advance", delay_seconds: int = 0) -> AgentJob:
    now = timezone.now()
    with transaction.atomic():
        existing = (
            AgentJob.objects.select_for_update()
            .filter(
                agent_run=run,
                job_type=job_type,
                status__in=[AgentJob.Status.QUEUED, AgentJob.Status.RUNNING],
            )
            .first()
        )
        if existing is not None:
            return existing
        return AgentJob.objects.create(
            job_type=job_type,
            agent_run=run,
            payload={"run_id": run.id},
            status=AgentJob.Status.QUEUED,
            available_at=now + timedelta(seconds=delay_seconds),
        )


def recover_expired_jobs(now=None) -> int:
    now = now or timezone.now()
    expired = AgentJob.objects.filter(
        status=AgentJob.Status.RUNNING, lease_expires_at__lte=now
    )
    recovered = 0
    for job in expired:
        with transaction.atomic():
            locked = AgentJob.objects.select_for_update().filter(pk=job.pk).first()
            if locked is None or locked.status != AgentJob.Status.RUNNING:
                continue
            if locked.lease_expires_at and locked.lease_expires_at > now:
                continue
            if locked.attempts >= locked.max_attempts:
                locked.status = AgentJob.Status.FAILED
                locked.last_error = "lease_expired_max_attempts"
            else:
                locked.status = AgentJob.Status.QUEUED
                locked.available_at = now
                locked.lease_owner = ""
                locked.lease_expires_at = None
                locked.last_error = "lease_expired_requeued"
            locked.save(
                update_fields=[
                    "status",
                    "available_at",
                    "lease_owner",
                    "lease_expires_at",
                    "last_error",
                    "updated_at",
                ]
            )
            recovered += 1
    return recovered


def claim_job(worker_id: str, *, now=None, lease_seconds: int | None = None) -> AgentJob | None:
    now = now or timezone.now()
    lease_seconds = lease_seconds or settings.AGENT_JOB_LEASE_SECONDS
    recover_expired_jobs(now=now)
    with transaction.atomic():
        job = (
            AgentJob.objects.select_for_update(skip_locked=True)
            .filter(status=AgentJob.Status.QUEUED, available_at__lte=now)
            .order_by("available_at", "id")
            .first()
        )
        if job is None:
            return None
        job.status = AgentJob.Status.RUNNING
        job.attempts += 1
        job.lease_owner = worker_id[:80]
        job.lease_expires_at = now + timedelta(seconds=lease_seconds)
        job.heartbeat_at = now
        job.save(
            update_fields=[
                "status",
                "attempts",
                "lease_owner",
                "lease_expires_at",
                "heartbeat_at",
                "updated_at",
            ]
        )
        return job


def heartbeat_job(job_id: int, worker_id: str) -> None:
    now = timezone.now()
    lease_seconds = settings.AGENT_JOB_LEASE_SECONDS
    AgentJob.objects.filter(
        pk=job_id, status=AgentJob.Status.RUNNING, lease_owner=worker_id
    ).update(
        heartbeat_at=now,
        lease_expires_at=now + timedelta(seconds=lease_seconds),
        updated_at=now,
    )


def finish_job(job: AgentJob, *, status: str, error: str = "") -> None:
    AgentJob.objects.filter(pk=job.pk, lease_owner=job.lease_owner).update(
        status=status,
        last_error=error[:500],
        lease_expires_at=None,
        updated_at=timezone.now(),
    )


def fail_job(job: AgentJob, error: str) -> AgentJob | None:
    """Requeue a job if attempts remain, otherwise mark failed."""
    now = timezone.now()
    with transaction.atomic():
        locked = AgentJob.objects.select_for_update().filter(pk=job.pk).first()
        if locked is None:
            return None
        if locked.status != AgentJob.Status.RUNNING:
            return locked
        if locked.attempts < locked.max_attempts:
            locked.status = AgentJob.Status.QUEUED
            locked.available_at = now
            locked.lease_owner = ""
            locked.lease_expires_at = None
            locked.last_error = error[:500]
        else:
            locked.status = AgentJob.Status.FAILED
            locked.lease_expires_at = None
            locked.last_error = error[:500]
        locked.save(
            update_fields=[
                "status",
                "available_at",
                "lease_owner",
                "lease_expires_at",
                "last_error",
                "updated_at",
            ]
        )
        return locked


def cancel_run_jobs(run: AgentRun) -> int:
    return AgentJob.objects.filter(
        agent_run=run,
        status__in=[AgentJob.Status.QUEUED, AgentJob.Status.RUNNING],
    ).update(status=AgentJob.Status.CANCELLED, updated_at=timezone.now())


__all__ = [
    "enqueue_run_job",
    "recover_expired_jobs",
    "claim_job",
    "heartbeat_job",
    "finish_job",
    "fail_job",
    "cancel_run_jobs",
]
