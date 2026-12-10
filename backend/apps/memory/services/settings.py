from __future__ import annotations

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
