"""DB-backed Agent worker: claim jobs with lease/heartbeat and advance runs."""

from __future__ import annotations

import logging
import os
import threading
import time

from django.conf import settings
from django.core.management.base import BaseCommand

from apps.agent.approvals import expire_stale_approvals
from apps.agent.models import AgentJob, AgentRun
from apps.agent.runtime import jobs as jobs_mod
from apps.agent.runtime import runtime

logger = logging.getLogger(__name__)


def process_job(job: AgentJob, worker_id: str, *, llm_client=None) -> str:
    run_id = job.agent_run_id or (job.payload or {}).get("run_id")
    mode = (job.payload or {}).get("mode", "advance")
    if not run_id:
        jobs_mod.finish_job(job, status=AgentJob.Status.FAILED, error="missing_run_id")
        return "failed"
    stop_heartbeat = threading.Event()
    heartbeat_interval = max(0.2, min(settings.AGENT_JOB_LEASE_SECONDS / 3.0, 10.0))

    def heartbeat_loop():
        from django.db import connection as heartbeat_connection

        try:
            while not stop_heartbeat.wait(heartbeat_interval):
                try:
                    jobs_mod.heartbeat_job(job.id, worker_id)
                except Exception:  # noqa: BLE001 - heartbeat failure must not crash tool
                    logger.warning("agent_job_heartbeat_failed job_id=%s", job.id)
        finally:
            heartbeat_connection.close()

    heartbeat_thread = threading.Thread(target=heartbeat_loop, daemon=True)
    heartbeat_thread.start()
    try:
        jobs_mod.heartbeat_job(job.id, worker_id)
        run = AgentRun.objects.filter(pk=run_id).first()
        if run is None:
            jobs_mod.finish_job(job, status=AgentJob.Status.FAILED, error="run_not_found")
            return "failed"
        runtime.advance_run(
            run_id,
            worker_id=worker_id,
            llm_client=llm_client,
            force_replan=(mode == "replan"),
        )
        still_running = AgentJob.objects.filter(
            pk=job.id, status=AgentJob.Status.RUNNING, lease_owner=worker_id
        ).exists()
        if not still_running:
            logger.warning("agent_job_lease_lost job_id=%s run_id=%s", job.id, run_id)
            return "stale"
        jobs_mod.finish_job(job, status=AgentJob.Status.SUCCEEDED)
        return "succeeded"
    except Exception as exc:  # noqa: BLE001
        logger.warning(
            "agent_job_failed job_id=%s run_id=%s error=%s",
            job.id,
            run_id,
            exc.__class__.__name__,
        )
        failed = jobs_mod.fail_job(job, f"worker_error:{exc.__class__.__name__}")
        if failed is not None and failed.status == AgentJob.Status.FAILED:
            runtime._fail_run(run_id, "AGENT_WORKER_ERROR", "Worker 多次执行失败")
        return "retry" if failed is not None and failed.status == AgentJob.Status.QUEUED else "failed"
    finally:
        stop_heartbeat.set()
        heartbeat_thread.join(timeout=2)


class Command(BaseCommand):
    help = "Run the MindFlow Agent worker (DB-backed queue with lease/heartbeat)."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="处理至多 --limit 个任务后退出")
        parser.add_argument("--limit", type=int, default=10)
        parser.add_argument("--sleep", type=float, default=2.0)
        parser.add_argument("--worker-id", default="")
        parser.add_argument(
            "--lease-seconds",
            type=int,
            default=settings.AGENT_JOB_LEASE_SECONDS,
        )

    def handle(self, *args, **options):
        worker_id = options["worker_id"] or f"agent-worker-{os.getpid()}"
        limit = max(1, options["limit"])
        lease_seconds = max(5, options["lease_seconds"])
        processed = 0
        idle_logged = False
        while True:
            expire_stale_approvals()
            job = jobs_mod.claim_job(worker_id, lease_seconds=lease_seconds)
            if job is None:
                if options["once"]:
                    break
                if not idle_logged:
                    self.stdout.write(f"agent worker {worker_id} idle")
                    idle_logged = True
                time.sleep(max(0.2, options["sleep"]))
                continue
            idle_logged = False
            outcome = process_job(job, worker_id)
            processed += 1
            self.stdout.write(
                f"job={job.id} type={job.job_type} outcome={outcome}"
            )
            if options["once"] and processed >= limit:
                break
        if options["once"]:
            self.stdout.write(f"processed={processed}")
