"""Tool execution boundary: schema validation, dispatch, output bounds."""

from __future__ import annotations

import json
import logging
from typing import Any

from django.conf import settings

from ..redaction import redact
from ..schema import validate_schema
from .builtins import HANDLERS
from .errors import ToolError

logger = logging.getLogger(__name__)


def limit_output(value: Any, max_bytes: int) -> Any:
    """Bound nested strings in tool output while keeping valid JSON."""
    if isinstance(value, dict):
        result = {}
        for key, item in value.items():
            result[str(key)[:120]] = limit_output(item, max_bytes)
        return result
    if isinstance(value, (list, tuple)):
        return [limit_output(item, max_bytes) for item in list(value)[:50]]
    if isinstance(value, str):
        data = value.encode("utf-8", errors="replace")
        if len(data) <= max_bytes:
            return value
        return data[:max_bytes].decode("utf-8", errors="replace") + "...[truncated]"
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    return str(value)[:max_bytes]


def validate_tool_input(tool_definition, input_data: dict) -> None:
    errors = validate_schema(tool_definition.input_schema, input_data, "$")
    if errors:
        raise ToolError(
            "INPUT_VALIDATION_FAILED",
            "工具参数校验失败: " + "; ".join(errors[:5]),
        )


def validate_tool_output(tool_definition, output: dict) -> None:
    if not isinstance(output, dict):
        raise ToolError("OUTPUT_INVALID", "工具返回非对象")
    if not isinstance(output.get("ok"), bool):
        raise ToolError("OUTPUT_INVALID", "工具返回缺少 ok 布尔字段")
    errors = validate_schema(tool_definition.output_schema or {"type": "object"}, output, "$")
    if errors:
        raise ToolError("OUTPUT_INVALID", "工具输出 Schema 校验失败")


def run_tool_handler(tool_definition, input_data: dict, ctx: dict) -> dict:
    """Run a registered handler; never executes model-provided shell text."""
    validate_tool_input(tool_definition, input_data)
    handler = HANDLERS.get(tool_definition.tool_name)
    if handler is None:
        raise ToolError("TOOL_NOT_FOUND", f"工具未实现: {tool_definition.tool_name}")
    try:
        output = handler(ctx, input_data)
    except ToolError:
        raise
    except Exception as exc:  # noqa: BLE001 - map to safe error code without leaking details
        logger.warning(
            "agent_tool_internal_error tool=%s error=%s",
            tool_definition.tool_name,
            exc.__class__.__name__,
        )
        raise ToolError("TOOL_INTERNAL_ERROR", "工具执行内部错误")
    output = limit_output(output, int(tool_definition.max_output_bytes))
    validate_tool_output(tool_definition, output)
    return output


def failure_output(error: ToolError) -> dict:
    return {
        "ok": False,
        "error_code": error.code,
        "error_message": error.message[:500],
        "retryable": bool(error.retryable),
    }


def precheck_tool_registration(tool_definition) -> None:
    if tool_definition is None:
        raise ToolError("TOOL_NOT_FOUND", "工具不存在")
    if not tool_definition.enabled:
        raise ToolError("TOOL_DISABLED", "工具未启用")


def redacted_for_storage(output: dict, max_bytes: int) -> dict:
    return redact(limit_output(output, max_bytes), max_text=max(500, min(max_bytes, 8000)))


__all__ = [
    "ToolError",
    "limit_output",
    "validate_tool_input",
    "validate_tool_output",
    "run_tool_handler",
    "failure_output",
    "precheck_tool_registration",
    "redacted_for_storage",
]
