"""Ordered, redacted agent event recording."""

from __future__ import annotations

from django.db import transaction
from django.db.models import Max

from .models import AgentEvent, AgentRun
from .redaction import redact


def record_event(
    run: AgentRun,
    event_type: str,
    *,
    payload: dict | None = None,
    step_id: int | None = None,
) -> AgentEvent:
    with transaction.atomic():
        AgentRun.objects.select_for_update().filter(pk=run.pk).first()
        last = (
            AgentEvent.objects.filter(agent_run_id=run.id)
            .aggregate(value=Max("sequence"))
            .get("value")
            or 0
        )
        return AgentEvent.objects.create(
            owner_id=run.owner_id,
            agent_run=run,
            event_type=event_type,
            step_id=step_id,
            payload_redacted=redact(payload or {}),
            sequence=last + 1,
        )


__all__ = ["record_event"]
