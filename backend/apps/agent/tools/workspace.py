"""Workspace path safety helpers (allowlist root + traversal/symlink protection)."""

from __future__ import annotations

import re
from pathlib import Path

from django.conf import settings

WORKSPACE_NAME_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
_SENSITIVE_NAMES = {
    ".env",
    "id_rsa",
    "id_ed25519",
    "credentials.json",
    "secrets",
    "signing.properties",
}
_SENSITIVE_SUFFIXES = (".pem", ".key", ".p12", ".keystore", ".jks", ".env")
_FORBIDDEN_DIRS = {".git", ".ssh", ".aws", ".android"}


class WorkspaceError(Exception):
    def __init__(self, code: str, message: str):
        self.code = code
        self.message = message
        super().__init__(message)


def workspace_root() -> Path:
    return Path(settings.AGENT_WORKSPACE_ROOT).resolve()


def resolve_workspace(workspace: str) -> Path:
    if not isinstance(workspace, str) or not WORKSPACE_NAME_RE.fullmatch(workspace):
        raise WorkspaceError("WORKSPACE_INVALID", "工作区名称非法")
    root = workspace_root()
    target = (root / workspace).resolve()
    try:
        target.relative_to(root)
    except ValueError:
        raise WorkspaceError("WORKSPACE_DENIED", "工作区路径越界")
    if target == root or not target.is_dir():
        raise WorkspaceError("WORKSPACE_NOT_FOUND", "工作区不存在")
    return target


def _check_sensitive(parts: tuple[str, ...]) -> None:
    for part in parts:
        lowered = part.lower()
        if lowered in _FORBIDDEN_DIRS or part in _SENSITIVE_NAMES:
            raise WorkspaceError("PATH_DENIED", "禁止访问敏感路径")
        if lowered.startswith(".env") or lowered.endswith(_SENSITIVE_SUFFIXES):
            raise WorkspaceError("PATH_DENIED", "禁止访问密钥或配置文件")


def validate_relative_path(relative: str, *, allow_empty: bool = False) -> tuple[str, ...]:
    if not isinstance(relative, str):
        raise WorkspaceError("PATH_INVALID", "路径必须是字符串")
    if not relative.strip():
        if allow_empty:
            return ()
        raise WorkspaceError("PATH_INVALID", "路径不能为空")
    if "\x00" in relative or "\\" in relative:
        raise WorkspaceError("PATH_INVALID", "路径包含非法字符")
    if relative.startswith("/") or re.match(r"^[A-Za-z]:", relative):
        raise WorkspaceError("PATH_DENIED", "禁止使用绝对路径")
    raw_parts = relative.split("/")
    parts: list[str] = []
    for part in raw_parts:
        if part in ("", "."):
            continue
        if part == "..":
            raise WorkspaceError("PATH_TRAVERSAL", "禁止路径穿越")
        parts.append(part)
    if not parts and not allow_empty:
        raise WorkspaceError("PATH_INVALID", "路径不能为空")
    _check_sensitive(tuple(parts))
    return tuple(parts)


def resolve_path(workspace: str, relative: str, *, allow_empty: bool = False) -> tuple[Path, Path]:
    ws_dir = resolve_workspace(workspace)
    parts = validate_relative_path(relative, allow_empty=allow_empty)
    current = ws_dir
    for part in parts[:-1]:
        candidate = current / part
        if candidate.exists():
            if candidate.is_symlink():
                raise WorkspaceError("PATH_SYMLINK", "禁止通过符号链接访问路径")
            if not candidate.is_dir():
                raise WorkspaceError("PATH_INVALID", "父路径不是目录")
        current = candidate
    target = current / parts[-1] if parts else ws_dir
    if target.exists() and target.is_symlink():
        raise WorkspaceError("PATH_SYMLINK", "禁止访问符号链接")
    try:
        resolved = target.resolve()
        resolved.relative_to(ws_dir)
    except ValueError:
        raise WorkspaceError("PATH_TRAVERSAL", "路径超出授权工作区")
    return ws_dir, target


def ensure_parent(ws_dir: Path, target: Path) -> None:
    parent = target.parent
    if parent == ws_dir:
        return
    try:
        parent.relative_to(ws_dir)
    except ValueError:
        raise WorkspaceError("PATH_TRAVERSAL", "父目录超出授权工作区")
    # Create parent directories one component at a time after re-checking symlinks.
    current = ws_dir
    for part in parent.relative_to(ws_dir).parts:
        candidate = current / part
        if candidate.exists():
            if candidate.is_symlink() or not candidate.is_dir():
                raise WorkspaceError("PATH_SYMLINK", "父路径不安全")
        else:
            candidate.mkdir()
        current = candidate


def read_text_file(target: Path) -> str:
    max_bytes = settings.AGENT_MAX_FILE_BYTES
    if not target.exists():
        raise WorkspaceError("FILE_NOT_FOUND", "文件不存在")
    if target.is_symlink():
        raise WorkspaceError("PATH_SYMLINK", "禁止读取符号链接")
    if not target.is_file():
        raise WorkspaceError("PATH_INVALID", "目标不是文件")
    if target.stat().st_size > max_bytes:
        raise WorkspaceError("FILE_TOO_LARGE", "文件超过大小限制")
    try:
        return target.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        raise WorkspaceError("FILE_NOT_TEXT", "仅支持 UTF-8 文本文件")


def write_text_file(target: Path, content: str, *, overwrite: bool) -> None:
    if not isinstance(content, str):
        raise WorkspaceError("CONTENT_INVALID", "内容必须是字符串")
    if len(content.encode("utf-8")) > settings.AGENT_MAX_FILE_BYTES:
        raise WorkspaceError("FILE_TOO_LARGE", "写入内容超过大小限制")
    if target.exists() and target.is_symlink():
        raise WorkspaceError("PATH_SYMLINK", "禁止写入符号链接")
    if target.exists() and target.is_dir():
        raise WorkspaceError("PATH_INVALID", "目标是目录")
    if target.exists() and not overwrite:
        raise WorkspaceError("FILE_EXISTS", "文件已存在")
    target.write_text(content, encoding="utf-8")


__all__ = [
    "WorkspaceError",
    "workspace_root",
    "resolve_workspace",
    "validate_relative_path",
    "resolve_path",
    "ensure_parent",
    "read_text_file",
    "write_text_file",
    "WORKSPACE_NAME_RE",
]
