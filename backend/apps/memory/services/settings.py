from __future__ import annotations

from dataclasses import dataclass

from django.conf import settings

from apps.common import error_codes
from apps.common.exceptions import AppError
from apps.memory.models import MemorySettings


def get_settings(user) -> MemorySettings:
    settings_obj, _ = MemorySettings.objects.get_or_create(user=user)
    return settings_obj


def get_mode(user) -> str:
    return get_settings(user).mode


def set_mode(user, mode: str) -> MemorySettings:
    valid = set(MemorySettings.Mode.values)
    if mode not in valid:
        raise AppError(
            code=error_codes.VALIDATION_ERROR,
            message="无效的记忆模式",
            status=400,
            details={"mode": ["只能是 normal、readonly 或 off"]},
        )
    settings_obj = get_settings(user)
    settings_obj.mode = mode
    settings_obj.save(update_fields=["mode", "updated_at"])
    return settings_obj


def ensure_write_allowed(user) -> None:
    mode = get_mode(user)
    if mode == MemorySettings.Mode.OFF:
        raise AppError(
            code=error_codes.MEMORY_DISABLED,
            message="长期记忆已关闭，不能写入或生成候选",
            status=409,
        )
    if mode == MemorySettings.Mode.READONLY:
        raise AppError(
            code=error_codes.MEMORY_READONLY,
            message="长期记忆处于只读模式，不能写入或生成候选",
            status=409,
        )


def memory_off(user) -> bool:
    return get_mode(user) == MemorySettings.Mode.OFF


def memory_readonly(user) -> bool:
    return get_mode(user) == MemorySettings.Mode.READONLY


def can_write(user) -> bool:
    return get_mode(user) == MemorySettings.Mode.NORMAL


@dataclass(frozen=True)
class EffectiveMemorySettings:
    auto_write_enabled: bool
    auto_write_threshold: float
    pending_threshold: float
    dreaming_enabled: bool
    retrieval_top_k: int
    max_active_entries: int


def effective(user) -> EffectiveMemorySettings:
    """Merge per-user overrides (nullable) with server defaults."""
    obj = get_settings(user)
    auto_threshold = (
        obj.auto_write_threshold
        if obj.auto_write_threshold is not None
        else settings.MEMORY_AUTO_WRITE_THRESHOLD
    )
    pending_threshold = (
        obj.pending_threshold
        if obj.pending_threshold is not None
        else settings.MEMORY_PENDING_THRESHOLD
    )
    # Guard against a reversed/invalid pair without raising in read paths.
    if pending_threshold > auto_threshold:
        pending_threshold = auto_threshold
    return EffectiveMemorySettings(
        auto_write_enabled=(
            obj.auto_write_enabled
            if obj.auto_write_enabled is not None
            else settings.MEMORY_AUTO_WRITE_ENABLED
        ),
        auto_write_threshold=auto_threshold,
        pending_threshold=pending_threshold,
        dreaming_enabled=(
            obj.dreaming_enabled
            if obj.dreaming_enabled is not None
            else settings.MEMORY_DREAMING_ENABLED
        ),
        retrieval_top_k=(
            obj.retrieval_top_k
            if obj.retrieval_top_k
            else settings.MEMORY_RETRIEVAL_TOP_K
        ),
        max_active_entries=(
            obj.max_active_entries
            if obj.max_active_entries
            else settings.MEMORY_MAX_ACTIVE_ENTRIES
        ),
    )
