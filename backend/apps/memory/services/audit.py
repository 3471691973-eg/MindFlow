from __future__ import annotations

from apps.memory.models import MemoryAuditLog


def log_action(
    *,
    user,
    action: str,
    target_type: str,
    target_id: str | int = "",
    details: dict | None = None,
) -> None:
    """Append an audit record without storing full memory content."""
    MemoryAuditLog.objects.create(
        user=user,
        action=action,
        target_type=target_type,
        target_id=str(target_id),
        details=details or {},
    )
