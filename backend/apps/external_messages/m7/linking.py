"""G4 project association, task linking and suppression helpers."""

from __future__ import annotations

import hashlib
import re
from difflib import SequenceMatcher

from django.conf import settings

from apps.projects.models import Project
from apps.tasks.models import Task

from ..models import AIInsight, AnalysisFeedback, TaskCandidate

_PUNCT_RE = re.compile(r"[\s\W_]+", re.UNICODE)


def normalize_text(value: str) -> str:
    return _PUNCT_RE.sub("", (value or "").lower())


def text_similarity(left: str, right: str) -> float:
    a = normalize_text(left)
    b = normalize_text(right)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    ratio = SequenceMatcher(None, a, b).ratio()
    shorter, longer = (a, b) if len(a) <= len(b) else (b, a)
    if len(shorter) >= 4 and shorter in longer:
        ratio = max(ratio, 0.82)
    return round(ratio, 4)


def _char_bigrams(text: str) -> set[str]:
    normalized = normalize_text(text)
    if len(normalized) < 2:
        return {normalized} if normalized else set()
    return {normalized[i : i + 2] for i in range(len(normalized) - 1)}


def task_match_score(
    *,
    title: str,
    description: str = "",
    task_title: str,
    task_description: str = "",
) -> float:
    """Combined title/description similarity for merging follow-up mentions."""
    title_score = text_similarity(title, task_title)
    combined = text_similarity(
        f"{title} {description}".strip(),
        f"{task_title} {task_description}".strip(),
    )
    score = max(title_score, combined * 0.92)
    old_norm = normalize_text(task_title)
    new_norm = normalize_text(f"{title} {description}")
    if len(old_norm) >= 4 and old_norm in new_norm:
        score = max(score, 0.86)
    elif len(normalize_text(title)) >= 4 and normalize_text(title) in normalize_text(task_title):
        score = max(score, 0.82)
    old_bigrams = _char_bigrams(task_title)
    new_bigrams = _char_bigrams(f"{title} {description}")
    if old_bigrams:
        overlap = len(old_bigrams & new_bigrams)
        coverage = overlap / max(1, len(old_bigrams))
        if overlap >= 2 and coverage >= 0.5:
            score = max(score, 0.58 + 0.2 * coverage)
    return round(min(1.0, score), 4)


def sha256_key(parts: list[str]) -> str:
    raw = "\x1f".join(part or "" for part in parts)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def insight_semantic_key(kind: str, title: str, project_id: int | None = None) -> str:
    return sha256_key(["insight", kind, normalize_text(title), str(project_id or "")])


def insight_fingerprint(
    *,
    kind: str,
    title: str,
    evidence_ids: list[int],
    conversation_id: str = "",
) -> str:
    return sha256_key(
        [
            "insight-fp",
            kind,
            normalize_text(title),
            ",".join(str(i) for i in sorted(evidence_ids)),
            conversation_id,
        ]
    )


def task_semantic_key(
    *,
    action: str,
    title: str,
    project_id: int | None = None,
    assignee_type: str = "unassigned",
) -> str:
    return sha256_key(
        ["task", action, normalize_text(title), str(project_id or ""), assignee_type]
    )


def task_fingerprint(
    *,
    action: str,
    title: str,
    evidence_ids: list[int],
    project_id: int | None,
    target_task_id: int | None = None,
    conversation_id: str = "",
) -> str:
    return sha256_key(
        [
            "task-fp",
            action,
            normalize_text(title),
            ",".join(str(i) for i in sorted(evidence_ids)),
            str(project_id or ""),
            str(target_task_id or ""),
            conversation_id,
        ]
    )


def match_project(
    user,
    text: str,
    *,
    project_name_hint: str | None = None,
) -> tuple[Project | None, float, str]:
    """Score the best matching user project.

    Returns (project_or_none, confidence, status) where status is
    ``suggested`` when confidence meets the medium threshold, else ``none``.
    AI suggestions never mutate the project itself.
    """
    projects = list(
        Project.objects.filter(user=user, deleted_at__isnull=True).exclude(
            status=Project.Status.ARCHIVED
        )
    )
    if not projects:
        return None, 0.0, "none"
    hint_norm = normalize_text(project_name_hint or "")
    body_norm = normalize_text(text or "")
    raw_lower = (text or "").lower()
    best: tuple[Project | None, float] = (None, 0.0)
    for project in projects:
        score = 0.0
        name_norm = normalize_text(project.name)
        if name_norm and name_norm == hint_norm:
            score = 1.0
        elif name_norm and name_norm in body_norm:
            score = max(score, 0.92)
        elif hint_norm and (name_norm in hint_norm or hint_norm in name_norm):
            score = max(score, 0.82)
        keywords = [k for k in (project.keywords or []) if k.strip()]
        if keywords:
            hits = sum(
                1
                for keyword in keywords
                if keyword.lower() in raw_lower or normalize_text(keyword) in body_norm
            )
            if hits:
                ratio = hits / len(keywords)
                score = max(score, min(0.88, 0.5 + 0.38 * ratio + 0.04 * min(hits, 3)))
        # Description / goal overlap as weaker signal.
        desc_terms = set(normalize_text(project.description + " " + project.goals)[i : i + 2] for i in range(0, max(0, len(normalize_text(project.description + " " + project.goals)) - 1)))
        if desc_terms:
            body_terms = set(
                body_norm[i : i + 2] for i in range(0, max(0, len(body_norm) - 1))
            )
            overlap = len(desc_terms & body_terms) / max(1, len(desc_terms))
            if overlap >= 0.25:
                score = max(score, min(0.75, 0.35 + overlap * 0.5))
        if score > best[1]:
            best = (project, round(score, 4))
    project, score = best
    if score >= settings.M7_PROJECT_MATCH_MEDIUM:
        return project, score, "suggested"
    return None, score, "none"


def project_level(score: float) -> str:
    if score >= settings.M7_PROJECT_MATCH_HIGH:
        return "high"
    if score >= settings.M7_PROJECT_MATCH_MEDIUM:
        return "medium"
    return "low"


def find_related_task(
    user,
    *,
    title: str,
    description: str = "",
    related_task_id: int | None = None,
    project_id: int | None = None,
    threshold: float = 0.62,
) -> Task | None:
    if related_task_id:
        task = Task.objects.filter(
            user=user, id=related_task_id, deleted_at__isnull=True
        ).first()
        if task is not None:
            return task
    candidates = Task.objects.filter(user=user, deleted_at__isnull=True).exclude(
        status__in=[Task.Status.DONE, Task.Status.CANCELLED]
    ).order_by("-updated_at", "-id")[:200]
    best: tuple[Task | None, float] = (None, 0.0)
    for task in candidates:
        score = task_match_score(
            title=title,
            description=description,
            task_title=task.title,
            task_description=task.description,
        )
        if project_id and task.project_id == project_id:
            score += 0.05
        if score > best[1]:
            best = (task, score)
    if best[0] is not None and best[1] >= threshold:
        return best[0]
    return None


def is_task_suppressed(user, semantic_key: str) -> bool:
    if not semantic_key:
        return False
    if TaskCandidate.objects.filter(
        user=user, semantic_key=semantic_key, status=TaskCandidate.Status.IGNORED
    ).exists():
        return True
    return AnalysisFeedback.objects.filter(
        user=user,
        action=AnalysisFeedback.Action.IGNORE,
        semantic_key=semantic_key,
    ).exists()


def is_insight_suppressed(user, semantic_key: str) -> bool:
    if not semantic_key:
        return False
    if AIInsight.objects.filter(
        user=user, semantic_key=semantic_key, status=AIInsight.Status.IGNORED
    ).exists():
        return True
    return AnalysisFeedback.objects.filter(
        user=user,
        action=AnalysisFeedback.Action.IGNORE,
        semantic_key=semantic_key,
    ).exists()


def find_pending_candidate(
    user,
    *,
    title: str,
    action: str,
    project_id: int | None,
    description: str = "",
) -> TaskCandidate | None:
    """Find an open candidate describing the same action/title for dedupe."""
    pending = TaskCandidate.objects.filter(
        user=user,
        status=TaskCandidate.Status.PENDING,
        action=action,
    ).order_by("-created_at")[:100]
    for candidate in pending:
        if project_id and candidate.project_id and candidate.project_id != project_id:
            continue
        score = task_match_score(
            title=title,
            description=description,
            task_title=candidate.title,
            task_description=candidate.description,
        )
        if score >= 0.68:
            return candidate
    return None
