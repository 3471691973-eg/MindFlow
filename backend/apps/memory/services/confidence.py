"""Deterministic confidence scoring for memory candidates.

The model's own confidence is never trusted. Instead we derive a score from
signals we can verify: who the speaker is talking about, whether the statement
is explicit or inferred, whether it reads as a durable fact, whether there is
verbatim evidence, and whether it conflicts with an existing memory.

Thresholds:
  * ``>= auto_write_threshold`` (default 0.85) -> write immediately
  * ``>= pending_threshold``   (default 0.60) -> park as a pending candidate
  * lower                                     -> drop
"""

from __future__ import annotations

import re

FIRST_PERSON = re.compile(r"我(?:的|在|是|用|学|读|住|做|从事|负责|习惯|偏好|喜欢|想|计划|打算|目前|正在|平时|一直)")
FIRST_PERSON_BARE = re.compile(r"(?:^|[^一-龥])我|我[^一-龥]")
THIRD_PERSON = re.compile(r"他|她|他们|她们|朋友的|同学的|同事的|老板的")
OTHER_POSSESSIVE = re.compile(r"我(?:的)?(?:朋友|同学|同事|老板|室友)")
SELF_POSSESSIVE = re.compile(r"我的|我们|我家|我(?:女|男)朋友|我(?:爸|妈|父母|家人|室友|同事|同学)")
DIRECTIVE = re.compile(r"记住|记一下|记下|记下来|别忘了|帮我记|请记|要记|记得|以后都|以后一直")
STABLE = re.compile(r"一直|长期|通常|习惯|平时|每天|经常|始终|一贯|向来|总是")
TRANSIENT = re.compile(r"今天|刚才|刚刚|这次|临时|明天|一会儿|待会|上周|昨天|现在这轮")
HYPOTHETICAL = re.compile(r"如果|假如|要是|万一|倘若|可能会|也许会|说不定|要是以后")

DURABLE_CATEGORIES = {"identity", "stack", "preference", "goals", "project", "constraint"}


def has_explicit_directive(text: str) -> bool:
    return bool(DIRECTIVE.search(text or ""))


def _has_first_person(text: str) -> bool:
    return bool(FIRST_PERSON.search(text or "")) or bool(FIRST_PERSON_BARE.search(text or ""))


def _is_self_relevant(text: str) -> bool:
    return bool(SELF_POSSESSIVE.search(text or ""))


def _clamp(value: float) -> float:
    return round(min(1.0, max(0.0, value)), 4)


def score(
    *,
    text: str,
    category: str,
    basis: str = "inferred",
    scope: str = "self",
    evidence: str = "",
    source_content: str = "",
    importance: int = 5,
    conflict: bool = False,
) -> float:
    """Return a confidence in [0, 1] from verifiable signals only."""
    text = text or ""
    evidence = evidence or ""
    source_content = source_content or ""
    basis = (basis or "inferred").strip().lower()
    scope = (scope or "self").strip().lower()

    value = 0.50

    if scope == "self":
        value += 0.22
    elif scope == "other":
        value += 0.02
    # general: no adjustment

    if basis == "explicit":
        value += 0.18
    else:
        value -= 0.18

    combined = f"{text}\n{evidence}"
    if basis == "explicit" and _has_first_person(combined):
        value += 0.08

    if has_explicit_directive(source_content):
        value += 0.15

    if STABLE.search(combined):
        value += 0.05
    if TRANSIENT.search(combined):
        value -= 0.12

    if evidence and source_content and evidence.strip() in source_content:
        value += 0.05

    if category in DURABLE_CATEGORIES:
        value += 0.05

    if importance >= 7:
        value += 0.03

    if scope == "other" and not _is_self_relevant(combined):
        # Pure third-party statements ("他很厉害") must not become user facts.
        value = min(value, 0.45)
    elif scope == "other":
        # About someone else but referred to as "my ...": keep it in pending at
        # most, never auto-write a person fact as a user-own fact.
        value = min(value, 0.80)

    if OTHER_POSSESSIVE.search(combined):
        # "我朋友的咖啡店" is about someone else's life, not the user's own
        # durable fact. Park it for review instead of auto-writing.
        value = min(value, 0.79)

    if THIRD_PERSON.search(combined) and scope == "self" and not _is_self_relevant(combined):
        value -= 0.10

    if HYPOTHETICAL.search(combined):
        # "如果我以后学 Rust…" is a plan/assumption, not a user fact.
        value = min(value, 0.45)

    if conflict:
        value -= 0.20

    return _clamp(value)


def infer_basis(candidate: dict) -> str:
    basis = str(candidate.get("basis") or "").strip().lower()
    if basis in {"explicit", "inferred"}:
        return basis
    evidence = str(candidate.get("evidence") or "")
    text = str(candidate.get("text") or "")
    return "explicit" if _has_first_person(f"{text}\n{evidence}") else "inferred"


def infer_scope(candidate: dict) -> str:
    scope = str(candidate.get("scope") or "").strip().lower()
    if scope in {"self", "other", "general"}:
        return scope
    combined = f"{candidate.get('text') or ''}\n{candidate.get('evidence') or ''}"
    if _is_self_relevant(combined) or _has_first_person(combined):
        return "self"
    if THIRD_PERSON.search(combined):
        return "other"
    # Extraction text is normally phrased as "用户…"; treat that as self.
    if "用户" in combined or "你" in combined:
        return "self"
    return "general"


def score_candidate(candidate: dict, *, source_content: str = "", conflict: bool = False) -> float:
    return score(
        text=str(candidate.get("text") or ""),
        category=str(candidate.get("category") or ""),
        basis=infer_basis(candidate),
        scope=infer_scope(candidate),
        evidence=str(candidate.get("evidence") or ""),
        source_content=source_content,
        importance=_coerce_importance(candidate.get("importance")),
        conflict=conflict,
    )


def _coerce_importance(value) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return 5
    return parsed if 1 <= parsed <= 10 else 5
