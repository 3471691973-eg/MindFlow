"""Built-in safe tools: project/task/document/workspace/test/git read-only."""

from __future__ import annotations

import os
import subprocess
import tempfile
import uuid
from pathlib import Path

from django.conf import settings
from django.db.models import Count
from django.utils import timezone

from apps.projects.models import Project
from apps.tasks.models import Task

from .errors import ToolError
from .workspace import (
    WorkspaceError,
    ensure_parent,
    read_text_file,
    resolve_path,
    resolve_workspace,
    write_text_file,
)

TASK_PATCH_TRANSITIONS = {
    ("todo", "doing"),
    ("doing", "todo"),
    ("suggested", "cancelled"),
    ("todo", "cancelled"),
    ("doing", "cancelled"),
}


def _ws_error(exc: WorkspaceError) -> ToolError:
    retryable = False
    return ToolError(exc.code, exc.message, retryable=retryable)


def _truncate(text: str, max_bytes: int) -> tuple[str, bool]:
    data = text.encode("utf-8", errors="replace")
    if len(data) <= max_bytes:
        return text, False
    return data[:max_bytes].decode("utf-8", errors="replace"), True


def _project_serialize(project: Project) -> dict:
    return {
        "id": project.id,
        "name": project.name,
        "description": project.description,
        "goals": project.goals,
        "status": project.status,
        "keywords": list(project.keywords or []),
    }


def _task_serialize(task: Task) -> dict:
    return {
        "id": task.id,
        "title": task.title,
        "description": task.description,
        "status": task.status,
        "priority": task.priority,
        "project_id": task.project_id,
        "due_expression": task.due_expression,
        "assignee_type": task.assignee_type,
        "updated_at": task.updated_at.isoformat() if task.updated_at else None,
    }


def _allowed_projects(ctx: dict) -> set[int]:
    return {int(x) for x in ctx.get("allowed_projects") or []}


def _owned_project(ctx: dict, project_id: int) -> Project:
    if project_id not in _allowed_projects(ctx):
        raise ToolError("SCOPE_DENIED", "项目不在授权范围")
    project = Project.objects.filter(
        user=ctx["user"], id=project_id, deleted_at__isnull=True
    ).first()
    if project is None:
        raise ToolError("PROJECT_NOT_FOUND", "项目不存在")
    return project


def _owned_task(ctx: dict, task_id: int) -> Task:
    task = Task.objects.filter(
        user=ctx["user"], id=task_id, deleted_at__isnull=True
    ).first()
    if task is None:
        raise ToolError("TASK_NOT_FOUND", "任务不存在")
    if task.project_id is None or task.project_id not in _allowed_projects(ctx):
        raise ToolError("SCOPE_DENIED", "任务所属项目不在授权范围")
    return task


def _workspace_dir_for(ctx: dict, workspace: str) -> Path:
    if workspace not in (ctx.get("allowed_workspaces") or []):
        raise ToolError("WORKSPACE_DENIED", "工作区不在授权范围")
    try:
        return resolve_workspace(workspace)
    except WorkspaceError as exc:
        raise _ws_error(exc)


def _resolve_file(ctx: dict, workspace: str, path: str, *, require_doc: bool = False):
    _workspace_dir_for(ctx, workspace)
    try:
        ws_dir, target = resolve_path(workspace, path)
    except WorkspaceError as exc:
        raise _ws_error(exc)
    if require_doc and target.suffix.lower() not in {".md", ".markdown", ".txt"}:
        raise ToolError("DOCUMENT_FORMAT_INVALID", "仅允许 .md/.markdown/.txt 文档")
    return ws_dir, target


def tool_project_list(ctx: dict, data: dict) -> dict:
    limit = int(data.get("limit") or 50)
    allowed = _allowed_projects(ctx)
    projects = Project.objects.filter(
        user=ctx["user"], deleted_at__isnull=True, id__in=allowed
    ).order_by("-updated_at", "-id")[:limit]
    return {"ok": True, "projects": [_project_serialize(p) for p in projects]}


def tool_project_get(ctx: dict, data: dict) -> dict:
    project = _owned_project(ctx, int(data["project_id"]))
    return {"ok": True, "project": _project_serialize(project)}


def tool_project_read_overview(ctx: dict, data: dict) -> dict:
    project = _owned_project(ctx, int(data["project_id"]))
    tasks = Task.objects.filter(
        user=ctx["user"], project=project, deleted_at__isnull=True
    )
    counts = {
        row["status"]: row["count"]
        for row in tasks.values("status").annotate(count=Count("id"))
    }
    recent = [
        _task_serialize(t)
        for t in tasks.exclude(status=Task.Status.DONE).order_by("-updated_at", "-id")[:10]
    ]
    return {
        "ok": True,
        "project": _project_serialize(project),
        "task_counts": counts,
        "open_tasks": recent,
    }


def tool_project_list_documents(ctx: dict, data: dict) -> dict:
    _owned_project(ctx, int(data["project_id"]))
    # Reuse the hardened workspace listing (symlink/sensitive/path checks).
    return _list_files(
        ctx,
        {"workspace": data["workspace"], "directory": data.get("directory") or ""},
        docs_only=True,
    )


def tool_task_list(ctx: dict, data: dict) -> dict:
    allowed = _allowed_projects(ctx)
    qs = Task.objects.filter(
        user=ctx["user"], deleted_at__isnull=True, project_id__in=allowed
    )
    if data.get("project_id") is not None:
        _owned_project(ctx, int(data["project_id"]))
        qs = qs.filter(project_id=int(data["project_id"]))
    if data.get("status"):
        qs = qs.filter(status=data["status"])
    limit = int(data.get("limit") or 50)
    return {"ok": True, "tasks": [_task_serialize(t) for t in qs.order_by("-updated_at", "-id")[:limit]]}


def tool_task_get(ctx: dict, data: dict) -> dict:
    task = _owned_task(ctx, int(data["task_id"]))
    return {"ok": True, "task": _task_serialize(task)}


def tool_task_create(ctx: dict, data: dict) -> dict:
    project = _owned_project(ctx, int(data["project_id"]))
    idem = ctx.get("idempotency_key") or f"run:{ctx['run'].id}:step:{ctx['step'].id}"
    client_request_id = uuid.uuid5(uuid.NAMESPACE_URL, f"mindflow-agent:{idem}")
    existing = Task.objects.filter(
        user=ctx["user"], client_request_id=client_request_id, deleted_at__isnull=True
    ).first()
    if existing is not None:
        return {
            "ok": True,
            "task": _task_serialize(existing),
            "idempotent": True,
            "verified": Task.objects.filter(
                user=ctx["user"], id=existing.id, deleted_at__isnull=True
            ).exists(),
        }
    task = Task.objects.create(
        user=ctx["user"],
        title=data["title"][:200],
        description=data.get("description", ""),
        priority=data.get("priority", Task.Priority.MEDIUM),
        due_expression=data.get("due_expression", ""),
        project=project,
        client_request_id=client_request_id,
        status=Task.Status.TODO,
        source=Task.Source.MANUAL,
        ai_generated=False,
        assignee_type="current_user",
    )
    verified = Task.objects.filter(
        user=ctx["user"],
        id=task.id,
        title=task.title,
        project_id=project.id,
        deleted_at__isnull=True,
    ).exists()
    return {
        "ok": True,
        "task": _task_serialize(task),
        "idempotent": False,
        "verified": verified,
    }


def tool_task_update(ctx: dict, data: dict) -> dict:
    task = _owned_task(ctx, int(data["task_id"]))
    if "project_id" in data:
        task.project = _owned_project(ctx, int(data["project_id"]))
    if "status" in data and data["status"] != task.status:
        if (task.status, data["status"]) not in TASK_PATCH_TRANSITIONS:
            raise ToolError("TASK_STATE_INVALID", "当前任务状态不允许该转换")
        task.status = data["status"]
    for field in ("title", "description", "priority"):
        if field in data:
            setattr(task, field, data[field])
    task.save()
    verified = Task.objects.filter(
        user=ctx["user"], id=task.id, title=task.title, status=task.status
    ).exists()
    return {"ok": True, "task": _task_serialize(task), "verified": verified}


def tool_task_complete(ctx: dict, data: dict) -> dict:
    task = _owned_task(ctx, int(data["task_id"]))
    if task.status == Task.Status.DONE:
        return {
            "ok": True,
            "task": _task_serialize(task),
            "idempotent": True,
            "verified": True,
        }
    if task.status not in {Task.Status.TODO, Task.Status.DOING}:
        raise ToolError("TASK_STATE_INVALID", "当前任务状态不能完成")
    task.status = Task.Status.DONE
    task.completed_at = timezone.now()
    task.save(update_fields=["status", "completed_at", "updated_at"])
    return {
        "ok": True,
        "task": _task_serialize(task),
        "idempotent": False,
        "verified": Task.objects.filter(
            user=ctx["user"], id=task.id, status=Task.Status.DONE
        ).exists(),
    }


def tool_document_read(ctx: dict, data: dict) -> dict:
    _, target = _resolve_file(ctx, data["workspace"], data["path"], require_doc=True)
    try:
        content = read_text_file(target)
    except WorkspaceError as exc:
        raise _ws_error(exc)
    content, truncated = _truncate(content, settings.AGENT_MAX_TOOL_OUTPUT_BYTES)
    return {"ok": True, "path": data["path"], "content": content, "truncated": truncated}


def _create_text(ctx: dict, data: dict, *, require_doc: bool) -> dict:
    ws_dir, target = _resolve_file(ctx, data["workspace"], data["path"], require_doc=require_doc)
    if target.exists():
        existing = read_text_file_safe(target)
        if existing == data["content"]:
            return {
                "ok": True,
                "path": data["path"],
                "verified": True,
                "created": False,
                "idempotent": True,
                "size": len(existing.encode("utf-8")),
            }
        raise ToolError("FILE_EXISTS", "文件已存在且内容不同，拒绝覆盖")
    try:
        ensure_parent(ws_dir, target)
        write_text_file(target, data["content"], overwrite=False)
        verified = read_text_file(target) == data["content"]
    except WorkspaceError as exc:
        raise _ws_error(exc)
    if not verified:
        raise ToolError("WRITE_VERIFY_FAILED", "写入后读取验证失败", retryable=True)
    return {
        "ok": True,
        "path": data["path"],
        "verified": True,
        "created": True,
        "size": len(data["content"].encode("utf-8")),
    }


def read_text_file_safe(target: Path) -> str:
    try:
        return read_text_file(target)
    except WorkspaceError as exc:
        raise _ws_error(exc)


def _update_text(ctx: dict, data: dict, *, require_doc: bool) -> dict:
    ws_dir, target = _resolve_file(ctx, data["workspace"], data["path"], require_doc=require_doc)
    if not target.exists():
        raise ToolError("FILE_NOT_FOUND", "文件不存在")
    try:
        write_text_file(target, data["content"], overwrite=True)
        verified = read_text_file(target) == data["content"]
    except WorkspaceError as exc:
        raise _ws_error(exc)
    if not verified:
        raise ToolError("WRITE_VERIFY_FAILED", "写入后读取验证失败", retryable=True)
    return {
        "ok": True,
        "path": data["path"],
        "verified": True,
        "size": len(data["content"].encode("utf-8")),
    }


def tool_document_create(ctx: dict, data: dict) -> dict:
    return _create_text(ctx, data, require_doc=True)


def tool_document_update(ctx: dict, data: dict) -> dict:
    return _update_text(ctx, data, require_doc=True)


def _list_files(ctx: dict, data: dict, *, docs_only: bool) -> dict:
    workspace = data["workspace"]
    _workspace_dir_for(ctx, workspace)
    directory = data.get("directory") or ""
    try:
        ws_dir, target = resolve_path(workspace, directory, allow_empty=True)
    except WorkspaceError as exc:
        raise _ws_error(exc)
    if not target.exists() or not target.is_dir():
        return {"ok": True, "files": []}
    files = []
    for path in sorted(target.rglob("*"))[:500]:
        if not path.is_file() or path.is_symlink():
            continue
        try:
            path.relative_to(ws_dir)
        except ValueError:
            continue
        try:
            # Reject any path with sensitive components or symlink parents.
            resolve_path(workspace, path.relative_to(ws_dir).as_posix())
        except WorkspaceError:
            continue
        if docs_only and path.suffix.lower() not in {".md", ".markdown", ".txt"}:
            continue
        files.append(path.relative_to(ws_dir).as_posix())
        if len(files) >= 100:
            break
    return {"ok": True, "files": files}


def tool_document_list(ctx: dict, data: dict) -> dict:
    return _list_files(ctx, data, docs_only=True)


def tool_workspace_list_files(ctx: dict, data: dict) -> dict:
    return _list_files(ctx, data, docs_only=False)


def tool_workspace_read_file(ctx: dict, data: dict) -> dict:
    _, target = _resolve_file(ctx, data["workspace"], data["path"])
    content = read_text_file_safe(target)
    content, truncated = _truncate(content, settings.AGENT_MAX_TOOL_OUTPUT_BYTES)
    return {"ok": True, "path": data["path"], "content": content, "truncated": truncated}


def tool_workspace_create_file(ctx: dict, data: dict) -> dict:
    return _create_text(ctx, data, require_doc=False)


def tool_workspace_update_file(ctx: dict, data: dict) -> dict:
    return _update_text(ctx, data, require_doc=False)


def tool_workspace_create_directory(ctx: dict, data: dict) -> dict:
    ws_dir, target = _resolve_file(ctx, data["workspace"], data["path"])
    try:
        if target.exists():
            if target.is_symlink() or not target.is_dir():
                raise ToolError("PATH_INVALID", "目标已存在且不是目录")
            return {"ok": True, "path": data["path"], "created": False}
        ensure_parent(ws_dir, target)
        target.mkdir()
    except WorkspaceError as exc:
        raise _ws_error(exc)
    except OSError as exc:
        raise ToolError("WRITE_FAILED", f"创建目录失败：{exc.__class__.__name__}")
    return {"ok": True, "path": data["path"], "created": True}


def tool_test_list_registered(ctx: dict, data: dict) -> dict:
    commands = [
        {
            "command_id": cid,
            "label": cfg.get("label", cid),
            "timeout_seconds": cfg.get("timeout_seconds", 60),
        }
        for cid, cfg in (settings.AGENT_TEST_COMMANDS or {}).items()
    ]
    return {"ok": True, "commands": commands}


def _sanitized_env(sandbox_tmp: str) -> dict:
    keep = {
        "PATH",
        "SYSTEMROOT",
        "WINDIR",
        "LANG",
        "LC_ALL",
        "PYTHONIOENCODING",
    }
    env = {k: v for k, v in os.environ.items() if k in keep}
    env.setdefault("PYTHONIOENCODING", "utf-8")
    # Isolated ephemeral HOME/TMP per tool execution; never inherit user home.
    env["HOME"] = sandbox_tmp
    env["USERPROFILE"] = sandbox_tmp
    env["TMP"] = sandbox_tmp
    env["TEMP"] = sandbox_tmp
    return env


def _posix_preexec():
    if os.name == "nt":
        return None

    def _limits():
        try:
            import resource

            cpu = max(1, int(settings.AGENT_TOOL_CPU_SECONDS)) + 1
            resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu))
            fsize = int(settings.AGENT_TOOL_FSIZE_MB) * 1024 * 1024
            resource.setrlimit(resource.RLIMIT_FSIZE, (fsize, fsize))
            mem = int(settings.AGENT_TOOL_MEMORY_MB) * 1024 * 1024
            resource.setrlimit(resource.RLIMIT_AS, (mem, mem))
            resource.setrlimit(resource.RLIMIT_NOFILE, (64, 64))
        except Exception:  # noqa: BLE001 - best effort on POSIX
            pass

    return _limits


def _terminate_process_tree(proc: subprocess.Popen) -> None:
    """Terminate the whole process tree (including grandchildren)."""
    if os.name == "nt":
        try:
            subprocess.run(
                ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=5,
                shell=False,
            )
        except Exception:  # noqa: BLE001
            pass
        try:
            proc.kill()
        except Exception:  # noqa: BLE001
            pass
        try:
            proc.wait(timeout=3)
        except Exception:  # noqa: BLE001
            pass
        return
    import signal

    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except Exception:  # noqa: BLE001
        try:
            proc.terminate()
        except Exception:
            pass
    try:
        proc.wait(timeout=2)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except Exception:  # noqa: BLE001
            try:
                proc.kill()
            except Exception:
                pass
        try:
            proc.wait(timeout=3)
        except Exception:  # noqa: BLE001
            pass


def run_process(
    argv: list[str],
    *,
    cwd: Path,
    timeout_seconds: int,
    max_bytes: int,
    cancel_check=None,
) -> tuple[int, str, bool, bool]:
    """Run a fixed argv (never shell=True) with timeout/cancel/output cap.

    Returns (exit_code, output, truncated, cancelled).
    """
    import threading
    import time

    with tempfile.TemporaryDirectory(prefix="mindflow-agent-exec-") as sandbox_tmp:
        kwargs: dict = {
            "cwd": str(cwd),
            "stdout": subprocess.PIPE,
            "stderr": subprocess.STDOUT,
            "stdin": subprocess.DEVNULL,
            "shell": False,
            "env": _sanitized_env(sandbox_tmp),
        }
        if os.name == "nt":
            kwargs["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        else:
            kwargs["start_new_session"] = True
            kwargs["preexec_fn"] = _posix_preexec()
        proc = subprocess.Popen(argv, **kwargs)
        chunks: list[bytes] = []
        total = {"bytes": 0, "truncated": False}
        lock = threading.Lock()

        def reader():
            assert proc.stdout is not None
            while True:
                chunk = proc.stdout.read(4096)
                if not chunk:
                    break
                with lock:
                    remaining = max_bytes - total["bytes"]
                    if remaining > 0:
                        chunks.append(chunk[:remaining])
                        total["bytes"] += min(len(chunk), remaining)
                    if len(chunk) > max(0, remaining):
                        total["truncated"] = True
                    elif total["bytes"] >= max_bytes:
                        total["truncated"] = True

        thread = threading.Thread(target=reader, daemon=True)
        thread.start()
        deadline = time.monotonic() + max(1, timeout_seconds)
        cancelled = False
        timed_out = False
        try:
            while proc.poll() is None:
                if cancel_check is not None and cancel_check():
                    cancelled = True
                    break
                if time.monotonic() >= deadline:
                    timed_out = True
                    break
                time.sleep(0.1)
            if cancelled or timed_out or proc.poll() is None:
                _terminate_process_tree(proc)
        finally:
            if proc.poll() is None:
                _terminate_process_tree(proc)
            thread.join(timeout=3)
            if proc.stdout is not None:
                proc.stdout.close()
        output = b"".join(chunks).decode("utf-8", errors="replace")
    if cancelled:
        raise ToolError("TOOL_CANCELLED", "工具执行已取消")
    if timed_out:
        raise ToolError("TOOL_TIMEOUT", "工具执行超时", retryable=True)
    return proc.returncode or 0, output, total["truncated"], False

def tool_test_run_registered(ctx: dict, data: dict) -> dict:
    command_id = data["command_id"]
    cfg = (settings.AGENT_TEST_COMMANDS or {}).get(command_id)
    if not cfg:
        raise ToolError("COMMAND_NOT_ALLOWED", "测试命令不在白名单中")
    ws_dir = _workspace_dir_for(ctx, data["workspace"])
    argv = list(cfg.get("argv") or [])
    if not argv:
        raise ToolError("COMMAND_NOT_ALLOWED", "命令模板为空")
    timeout = min(
        int(cfg.get("timeout_seconds", 60)),
        int(ctx.get("timeout_seconds") or settings.AGENT_COMMAND_TIMEOUT_SECONDS),
    )
    max_bytes = min(
        int(ctx.get("max_output_bytes") or settings.AGENT_MAX_TOOL_OUTPUT_BYTES),
        settings.AGENT_MAX_TOOL_OUTPUT_BYTES,
    )
    exit_code, output, truncated, _ = run_process(
        argv,
        cwd=ws_dir,
        timeout_seconds=timeout,
        max_bytes=max_bytes,
        cancel_check=ctx.get("cancel_check"),
    )
    return {
        "ok": exit_code == 0,
        "command_id": command_id,
        "exit_code": exit_code,
        "passed": exit_code == 0,
        "output": output,
        "truncated": truncated,
        "workspace": data["workspace"],
    }


def tool_test_get_result(ctx: dict, data: dict) -> dict:
    from ..models import ToolExecution

    execution = ToolExecution.objects.filter(
        owner=ctx["user"], id=int(data["execution_id"])
    ).first()
    if execution is None:
        raise ToolError("EXECUTION_NOT_FOUND", "工具执行记录不存在")
    return {"ok": True, "execution_id": execution.id, "result": execution.output_redacted}


def _git(ctx: dict, data: dict, args: list[str]) -> dict:
    ws_dir = _workspace_dir_for(ctx, data["workspace"])
    max_bytes = settings.AGENT_MAX_TOOL_OUTPUT_BYTES
    exit_code, output, truncated, _ = run_process(
        ["git", *args],
        cwd=ws_dir,
        timeout_seconds=15,
        max_bytes=max_bytes,
        cancel_check=ctx.get("cancel_check"),
    )
    if exit_code != 0:
        raise ToolError("GIT_ERROR", f"git 命令失败（exit {exit_code}）")
    return {"ok": True, "workspace": data["workspace"], "output": output, "truncated": truncated}


def _git_safe_path(ctx: dict, data: dict) -> str | None:
    if "path" not in data or data["path"] is None:
        return None
    path = data["path"]
    try:
        ws_dir, target = resolve_path(data["workspace"], path, allow_empty=True)
        rel = target.relative_to(ws_dir).as_posix() if target != ws_dir else "."
    except (WorkspaceError, ValueError) as exc:
        if isinstance(exc, WorkspaceError):
            raise _ws_error(exc)
        raise ToolError("PATH_INVALID", "路径非法")
    if rel.startswith("-"):
        raise ToolError("PATH_INVALID", "路径非法")
    return rel


def tool_git_status(ctx: dict, data: dict) -> dict:
    return _git(ctx, data, ["status", "--short", "--branch"])


def tool_git_diff(ctx: dict, data: dict) -> dict:
    path = _git_safe_path(ctx, data)
    args = ["diff", "--no-color"]
    if path:
        args += ["--", path]
    return _git(ctx, data, args)


def tool_git_log(ctx: dict, data: dict) -> dict:
    limit = int(data.get("limit") or 10)
    return _git(ctx, data, ["log", "--oneline", "-n", str(limit)])


def tool_git_branch_list(ctx: dict, data: dict) -> dict:
    return _git(ctx, data, ["branch", "--list", "--format=%(refname:short)"])


HANDLERS = {
    "project.list": tool_project_list,
    "project.get": tool_project_get,
    "project.read_overview": tool_project_read_overview,
    "project.list_documents": tool_project_list_documents,
    "task.list": tool_task_list,
    "task.get": tool_task_get,
    "task.create": tool_task_create,
    "task.update": tool_task_update,
    "task.complete": tool_task_complete,
    "document.read": tool_document_read,
    "document.create": tool_document_create,
    "document.update": tool_document_update,
    "document.list": tool_document_list,
    "workspace.list_files": tool_workspace_list_files,
    "workspace.read_file": tool_workspace_read_file,
    "workspace.create_file": tool_workspace_create_file,
    "workspace.update_file": tool_workspace_update_file,
    "workspace.create_directory": tool_workspace_create_directory,
    "test.list_registered": tool_test_list_registered,
    "test.run_registered": tool_test_run_registered,
    "test.get_result": tool_test_get_result,
    "git.status": tool_git_status,
    "git.diff": tool_git_diff,
    "git.log": tool_git_log,
    "git.branch_list": tool_git_branch_list,
}
