"""Deterministic confidence scoring.

Model self-reported confidence is only one input. Evidence count, time
precision, assignee clarity and conflict state adjust the final score so a
high self-reported number with weak evidence cannot become an auto-candidate.
"""

from __future__ import annotations

from django.conf import settings

TIME_FACTORS = {
    "explicit_date": 1.0,
    "relative": 0.94,
    "vague": 0.82,
    "unknown": 0.88,
}
ASSIGNEE_FACTORS = {
    "current_user": 1.0,
    "other": 0.88,
    "unassigned": 0.76,
}


def clamp(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


def evidence_factor(evidence_count: int) -> float:
    count = max(0, int(evidence_count or 0))
    if count <= 0:
        return 0.0
    if count == 1:
        return 0.65
    if count == 2:
        return 0.80
    if count == 3:
        return 0.92
    return 1.0


def adjust_confidence(
    model_confidence: float,
    evidence_count: int,
    *,
    time_precision: str = "unknown",
    assignee_type: str | None = None,
    conflict: bool = False,
    historical_support: bool = False,
) -> float:
    model = clamp(model_confidence)
    ev = evidence_factor(evidence_count)
    score = model * (0.55 + 0.45 * ev)
    if assignee_type is not None:
        score *= ASSIGNEE_FACTORS.get(assignee_type, 0.76)
    elif time_precision:
        score *= TIME_FACTORS.get(time_precision, 0.88)
    if assignee_type is not None and time_precision:
        # Apply time factor for tasks/events that carry a time expression too,
        # but avoid double-penalising missing precision for timeless insights.
        if time_precision in {"vague", "relative", "explicit_date"}:
            score *= TIME_FACTORS.get(time_precision, 0.88)
    if conflict:
        score *= 0.70
    if historical_support:
        score = min(1.0, score + 0.05)
    return round(clamp(score), 4)


def confidence_level(confidence: float) -> str:
    value = clamp(confidence)
    if value >= settings.M7_CONFIDENCE_HIGH:
        return "high"
    if value >= settings.M7_CONFIDENCE_MEDIUM:
        return "medium"
    return "low"
