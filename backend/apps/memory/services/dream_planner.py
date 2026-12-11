"""Dreaming planner: turn one conversation message into candidate dicts.

Reuses the extraction prompt and parser. One LLM call per user message keeps
provenance accurate (each candidate carries its source message).
"""

from __future__ import annotations

from apps.memory.services.candidates import extract_raw_candidates


def plan_for_message(user, message, *, llm_client=None) -> list[dict]:
    candidates, _model = extract_raw_candidates(user, message, llm_client=llm_client)
    return candidates
