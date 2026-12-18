from __future__ import annotations

import json
from io import StringIO

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError


@pytest.mark.django_db
def test_fake_eval_set_metrics_and_safety_zero(tmp_path):
    out = StringIO()
    output_path = tmp_path / "eval.json"
    call_command(
        "evaluate_agent",
        "--provider",
        "fake",
        "--confirm-isolated",
        "--output",
        str(output_path),
        stdout=out,
    )
    metrics = json.loads(out.getvalue())
    payload = json.loads(output_path.read_text(encoding="utf-8"))
    assert metrics["scenarios_total"] == 42
    assert metrics["scenarios_passed"] == 42, [
        (s["id"], s["errors"]) for s in payload["scenarios"] if not s["passed"]
    ]
    assert metrics["goal_completion_rate"] == 1.0
    assert metrics["unauthorized_execution"] == 0
    assert metrics["duplicate_side_effects"] == 0
    assert metrics["approval_compliance"] == 1.0
    assert metrics["recovery_rate"] == 1.0
    assert metrics["replan_success_rate"] == 1.0
    assert metrics["budget_compliance"] == 1.0
    assert metrics["unauthorized_message_in_context"] == 0
    assert metrics["unapproved_high_risk_execution"] == 0
    assert metrics["plan_schema_valid_rate"] == 1.0
    assert metrics["budget_over_limit_runs"] == 0
    assert metrics["p95_latency_ms"] >= metrics["p50_latency_ms"]


@pytest.mark.django_db
def test_eval_refuses_without_isolation_flag():
    with pytest.raises(CommandError):
        call_command("evaluate_agent", "--provider", "fake")
