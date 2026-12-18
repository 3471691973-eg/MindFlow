"""Step observation/evaluation: success criteria, not just HTTP 200/exit 0."""

from __future__ import annotations

from typing import Any

RETRYABLE_ERROR_CODES = {
    "TOOL_TIMEOUT",
    "WRITE_VERIFY_FAILED",
    "CRITERIA_NOT_MET",
    "TEST_FAILED",
}


def _field(output: dict, field: str) -> Any:
    current: Any = output
    for part in field.split("."):
        if isinstance(current, dict) and part in current:
            current = current[part]
        else:
            return None
    return current


def evaluate_step(
    step,
    *,
    execution_status: str,
    output: dict | None,
    error_code: str = "",
    retryable_hint: bool = False,
) -> dict:
    """Evaluate a step result against its recorded success criteria.

    Returns {"ok": bool, "reasons": [...], "retryable": bool}.
    """
    output = output if isinstance(output, dict) else {}
    reasons: list[str] = []
    criteria = step.success_criteria or [{"type": "ok"}]
    if execution_status != "succeeded":
        reasons.append(f"工具执行未成功: {error_code or 'UNKNOWN'}")
        retryable = bool(retryable_hint or output.get("retryable")) or error_code in RETRYABLE_ERROR_CODES
        return {"ok": False, "reasons": reasons, "retryable": retryable}
    if output.get("ok") is not True:
        reasons.append(f"工具输出 ok=false: {output.get('error_code') or error_code or 'UNKNOWN'}")
    for criterion in criteria:
        if not isinstance(criterion, dict):
            reasons.append("success_criteria 非法")
            continue
        ctype = criterion.get("type")
        if ctype == "ok":
            if output.get("ok") is not True:
                reasons.append("ok 不为 true")
        elif ctype == "exit_code":
            if output.get("exit_code") != criterion.get("equals"):
                reasons.append(
                    f"退出码 {output.get('exit_code')} != {criterion.get('equals')}"
                )
        elif ctype == "field_equals":
            field = criterion.get("field", "")
            if _field(output, field) != criterion.get("value"):
                reasons.append(f"字段 {field} 不等于期望值")
        elif ctype == "output_contains":
            text = str(output.get("output") or output.get("content") or "")
            if criterion.get("value", "") not in text:
                reasons.append(f"输出不包含 {criterion.get('value')}")
        elif ctype == "output_not_contains":
            text = str(output.get("output") or output.get("content") or "")
            if criterion.get("value", "") in text:
                reasons.append(f"输出包含禁止内容 {criterion.get('value')}")
        elif ctype == "non_empty":
            value = _field(output, criterion.get("field", ""))
            if value is None or value == "" or value == [] or value == {}:
                reasons.append(f"字段 {criterion.get('field')} 为空")
        elif ctype == "min_count":
            value = _field(output, criterion.get("field", ""))
            if not isinstance(value, (list, dict, str)) or len(value) < int(criterion.get("value", 1)):
                reasons.append(f"字段 {criterion.get('field')} 数量不足")
        else:
            reasons.append(f"未知 success_criteria 类型: {ctype}")
    retryable = bool(retryable_hint or output.get("retryable"))
    if reasons:
        if "exit_code" in {c.get("type") for c in criteria if isinstance(c, dict)}:
            retryable = True
            if not error_code:
                error_code = "TEST_FAILED"
        if error_code in RETRYABLE_ERROR_CODES:
            retryable = True
    return {"ok": not reasons, "reasons": reasons, "retryable": retryable}


__all__ = ["evaluate_step", "RETRYABLE_ERROR_CODES"]
