"""Tiny dependency-free JSON Schema validator for agent tool/plan schemas."""

from __future__ import annotations

import json
import re
from typing import Any

SUPPORTED_TYPES = {"object", "array", "string", "integer", "number", "boolean", "null"}


def _type_ok(expected: str, value: Any) -> bool:
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    if expected == "string":
        return isinstance(value, str)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "null":
        return value is None
    return True


def validate_schema(schema: dict | None, data: Any, path: str = "$") -> list[str]:
    """Return a list of validation error strings (empty means valid)."""
    if not schema or schema is True:
        return []
    if schema is False:
        return [f"{path}: schema 禁止任何值"]
    errors: list[str] = []
    expected = schema.get("type")
    if expected:
        types = expected if isinstance(expected, list) else [expected]
        if not any(_type_ok(t, data) for t in types):
            errors.append(f"{path}: 期望类型 {expected}")
            return errors
    if "enum" in schema and data not in schema["enum"]:
        errors.append(f"{path}: 不在允许枚举内")
    if isinstance(data, str):
        if "minLength" in schema and len(data) < schema["minLength"]:
            errors.append(f"{path}: 字符串过短")
        if "maxLength" in schema and len(data) > schema["maxLength"]:
            errors.append(f"{path}: 字符串过长")
        if "pattern" in schema:
            try:
                if not re.fullmatch(schema["pattern"], data):
                    errors.append(f"{path}: 不符合格式要求")
            except re.error:
                errors.append(f"{path}: schema pattern 非法")
    if isinstance(data, (int, float)) and not isinstance(data, bool):
        if "minimum" in schema and data < schema["minimum"]:
            errors.append(f"{path}: 小于最小值")
        if "maximum" in schema and data > schema["maximum"]:
            errors.append(f"{path}: 大于最大值")
    if isinstance(data, dict):
        props = schema.get("properties") or {}
        for key in schema.get("required") or []:
            if key not in data:
                errors.append(f"{path}: 缺少必填字段 {key}")
        if schema.get("additionalProperties") is False:
            for key in data:
                if key not in props:
                    errors.append(f"{path}: 不允许字段 {key}")
        for key, value in data.items():
            if key in props:
                errors.extend(validate_schema(props[key], value, f"{path}.{key}"))
            elif isinstance(schema.get("additionalProperties"), dict):
                errors.extend(
                    validate_schema(schema["additionalProperties"], value, f"{path}.{key}")
                )
    if isinstance(data, list):
        if "minItems" in schema and len(data) < schema["minItems"]:
            errors.append(f"{path}: 数组元素过少")
        if "maxItems" in schema and len(data) > schema["maxItems"]:
            errors.append(f"{path}: 数组元素过多")
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            for idx, item in enumerate(data):
                errors.extend(validate_schema(item_schema, item, f"{path}[{idx}]"))
    return errors


def canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def input_hash(value: Any) -> str:
    import hashlib

    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


__all__ = ["validate_schema", "canonical_json", "input_hash"]
