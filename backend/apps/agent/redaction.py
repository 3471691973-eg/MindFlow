"""Redaction helpers for agent events, audit rows and logs."""

from __future__ import annotations

import re
from typing import Any

_SENSITIVE_KEY_PARTS = (
    "password",
    "passwd",
    "secret",
    "token",
    "api_key",
    "apikey",
    "authorization",
    "cookie",
    "credential",
    "private_key",
)
MAX_TEXT = 500
MAX_ITEMS = 20
_SECRET_RE = re.compile(
    r"(?i)(sk-[a-z0-9_-]{8,}|ghp_[A-Za-z0-9]{10,}|AKIA[0-9A-Z]{12,}|Bearer\s+[A-Za-z0-9._-]{8,})"
)


def _scrub_text(text: str) -> str:
    return _SECRET_RE.sub("[REDACTED]", text)


def redact(value: Any, *, max_text: int = MAX_TEXT, depth: int = 0) -> Any:
    if depth > 5:
        return "[TRUNCATED]"
    if isinstance(value, dict):
        result = {}
        for idx, (key, item) in enumerate(value.items()):
            if idx >= 50:
                result["_truncated_keys"] = True
                break
            lowered = str(key).lower()
            if any(part in lowered for part in _SENSITIVE_KEY_PARTS):
                result[str(key)] = "[REDACTED]"
            else:
                result[str(key)] = redact(item, max_text=max_text, depth=depth + 1)
        return result
    if isinstance(value, (list, tuple)):
        items = [redact(item, max_text=max_text, depth=depth + 1) for item in value[:MAX_ITEMS]]
        if len(value) > MAX_ITEMS:
            items.append("...[truncated]")
        return items
    if isinstance(value, str):
        cleaned = _scrub_text(value)
        if len(cleaned) > max_text:
            return cleaned[:max_text] + "...[truncated]"
        return cleaned
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    text = str(value)
    return text[:max_text] + ("...[truncated]" if len(text) > max_text else "")


__all__ = ["redact"]
