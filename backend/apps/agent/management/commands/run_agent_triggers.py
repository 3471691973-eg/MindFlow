"""Evaluate limited proactive Agent triggers with idempotency/frequency guards."""

from __future__ import annotations

from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.agent import runtime
from apps.agent.models import AgentTrigger
from apps.agent.policies import ensure_policy
from apps.projects.models import Project
from apps.tasks.models import Task


def _condition_met(trigger: AgentTrigger) -> bool:
    cond = trigger.condition_json or {}
    if trigger.condition_type == "schedule":
        return True
    if trigger.condition_type == "project_status_equals":
        try:
            pid = int(cond.get("project_id"))
        except (TypeError, ValueError):
            return False
        return Project.objects.filter(
            user=trigger.owner,
            id=pid,
            status=cond.get("status"),
            deleted_at__isnull=True,
        ).exists()
    if trigger.condition_type == "task_status_exists":
        try:
            pid = int(cond.get("project_id"))
        except (TypeError, ValueError):
            return False
        return Task.objects.filter(
            user=trigger.owner,
            project_id=pid,
            status=cond.get("status"),
            deleted_at__isnull=True,
        ).exists()
    return False


def run_due_triggers(now=None, limit: int = 20) -> int:
    now = now or timezone.now()
    triggers = AgentTrigger.objects.filter(
        enabled=True,
        owner__agent_policy__proactive_enabled=True,
        owner__agent_policy__kill_switch=False,
        owner__agent_policy__enabled=True,
    ).filter(
        # next_run_at may be null for a newly enabled trigger.
        **{"next_run_at__lte": now}
    ) | AgentTrigger.objects.filter(
        enabled=True,
        next_run_at__isnull=True,
        owner__agent_policy__proactive_enabled=True,
        owner__agent_policy__kill_switch=False,
    )
    created_count = 0
    for trigger in list(triggers.distinct().order_by("id")[:limit]):
        try:
            if not _condition_met(trigger):
                AgentTrigger.objects.filter(pk=trigger.pk).update(
                    next_run_at=now + timedelta(seconds=trigger.interval_seconds),
                    updated_at=now,
                )
                continue
            window = int(now.timestamp() // max(1, trigger.interval_seconds))
            idem = f"trigger:{trigger.id}:{window}"
            run, created = runtime.create_run(
                trigger.owner,
                goal=trigger.goal,
                context_refs=[{"type": "trigger", "id": trigger.id}],
                idempotency_key=idem,
                trigger="proactive",
            )
            if created:
                created_count += 1
            trigger.last_triggered_at = now
            trigger.next_run_at = now + timedelta(seconds=max(1, trigger.interval_seconds))
            trigger.last_run = run
            trigger.save(
                update_fields=["last_triggered_at", "next_run_at", "last_run", "updated_at"]
            )
        except Exception:  # noqa: BLE001 - one trigger must not break others
            AgentTrigger.objects.filter(pk=trigger.pk).update(
                next_run_at=now + timedelta(seconds=max(1, trigger.interval_seconds)),
                updated_at=now,
            )
    return created_count


class Command(BaseCommand):
    help = "Run enabled Agent triggers once (schedule / project / task conditions)."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true")
        parser.add_argument("--limit", type=int, default=20)

    def handle(self, *args, **options):
        now = timezone.now()
        count = run_due_triggers(now=now, limit=max(1, options["limit"]))
        self.stdout.write(f"triggered={count}")
        if not options["once"]:
            return
