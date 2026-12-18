"""Deterministic time parsing/validation for model output.

The model may return ISO timestamps; the server validates and normalizes them
to UTC. Relative/vague expressions stay as expressions unless the model
supplied a valid normalized timestamp.
"""

from __future__ import annotations

from datetime import datetime, timezone as dt_timezone

from django.utils.dateparse import parse_datetime

PRECISIONS = ("explicit_date", "relative", "vague", "unknown")


def normalize_time_value(value) -> tuple[datetime | None, bool]:
    """Return (utc_datetime_or_none, is_valid).

    ``None``/empty input is valid (means unknown). Malformed strings are
    invalid so the caller can drop the item instead of persisting garbage.
    """
    if value is None:
        return None, True
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str):
        text = value.strip()
        if not text or text.lower() in {"null", "none", "unknown"}:
            return None, True
        try:
            parsed = parse_datetime(text)
        except (ValueError, TypeError):
            return None, False
        if parsed is None:
            return None, False
    else:
        return None, False
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt_timezone.utc)
    return parsed.astimezone(dt_timezone.utc), True


def normalize_precision(value, *, expression: str = "", normalized: datetime | None = None) -> str:
    raw = str(value or "").strip().lower()
    if raw in PRECISIONS:
        return raw
    if normalized is not None:
        return "explicit_date"
    text = (expression or "").strip()
    if not text:
        return "unknown"
    if any(word in text for word in ("大概", "左右", "尽快", "回头", "改天", "有空", "稍后")):
        return "vague"
    if any(word in text for word in ("明天", "后天", "下周", "周三", "上午", "下午", "晚上", "点", "小时后", "之前")):
        return "relative"
    return "unknown"
