from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from apps.agent import runtime
from apps.agent.models import AgentPlan, AgentStep
from apps.agent.tools.errors import ToolError
from apps.agent.tools.executor import run_tool_handler, validate_tool_input
from apps.agent.tools.registry import get_tool, sync_tool_definitions
from apps.tasks.models import Task
from tests.agent.conftest import grant_tool


def _ctx(user, project, run=None, step=None, *, idempotency_key="direct-tool-key", **overrides):
    data = {
        "user": user,
        "run": run,
        "step": step,
        "execution": None,
        "allowed_projects": [project.id] if project else [],
        "allowed_workspaces": ["demo"],
        "idempotency_key": idempotency_key,
        "timeout_seconds": 10,
        "max_output_bytes": 4096,
        "cancel_check": None,
    }
    data.update(overrides)
    return data


def _dummy_run_step(user):
    run, _ = runtime.create_run(user, goal="直接工具测试")
    plan = AgentPlan.objects.create(agent_run=run, version=1, goal_summary="tools")
    agent_step = AgentStep.objects.create(
        agent_run=run,
        plan=plan,
        step_key="s1",
        sequence=1,
        title="tool",
        tool_name="project.get",
        input_json={},
    )
    return run, agent_step


@pytest.mark.django_db
def test_project_and_task_tools_and_idempotency(user, project, workspace_root, agent_policy):
    sync_tool_definitions()
    run, step = _dummy_run_step(user)
    ctx = _ctx(user, project, run, step, idempotency_key="task-tool-key")
    result = run_tool_handler(get_tool("project.list"), {"limit": 10}, ctx)
    assert result["ok"] is True and [p["id"] for p in result["projects"]] == [project.id]
    result = run_tool_handler(get_tool("project.get"), {"project_id": project.id}, ctx)
    assert result["project"]["name"] == "测试项目"
    overview = run_tool_handler(get_tool("project.read_overview"), {"project_id": project.id}, ctx)
    assert overview["project"]["id"] == project.id
    assert overview["task_counts"] == {} or isinstance(overview["task_counts"], dict)
    docs = run_tool_handler(
        get_tool("project.list_documents"),
        {"project_id": project.id, "workspace": "demo", "directory": "docs"},
        ctx,
    )
    assert docs["ok"] is True

    # Creating task twice with same idempotency key returns same task (no duplicate).
    created = run_tool_handler(
        get_tool("task.create"),
        {"title": "整理文档", "project_id": project.id, "priority": "high"},
        ctx,
    )
    assert created["ok"] is True and created["idempotent"] is False
    task_id = created["task"]["id"]
    again = run_tool_handler(
        get_tool("task.create"),
        {"title": "整理文档", "project_id": project.id, "priority": "high"},
        ctx,
    )
    assert again["idempotent"] is True
    assert again["task"]["id"] == task_id
    assert Task.objects.filter(user=user).count() == 1

    listed = run_tool_handler(get_tool("task.list"), {"project_id": project.id}, ctx)
    assert [t["id"] for t in listed["tasks"]] == [task_id]
    got = run_tool_handler(get_tool("task.get"), {"task_id": task_id}, ctx)
    assert got["task"]["title"] == "整理文档"
    updated = run_tool_handler(
        get_tool("task.update"),
        {"task_id": task_id, "title": "整理开发文档", "status": "doing"},
        ctx,
    )
    assert updated["task"]["status"] == "doing"
    completed = run_tool_handler(get_tool("task.complete"), {"task_id": task_id}, ctx)
    assert completed["task"]["status"] == "done"
    repeated = run_tool_handler(get_tool("task.complete"), {"task_id": task_id}, ctx)
    assert repeated["idempotent"] is True
    # Invalid transition done -> doing
    with pytest.raises(ToolError) as exc:
        run_tool_handler(get_tool("task.update"), {"task_id": task_id, "status": "doing"}, ctx)
    assert exc.value.code == "TASK_STATE_INVALID"

    # Scope check: ctx allowed_projects without project -> denied in handler.
    other = project.__class__.objects.create(user=user, name="范围外项目")
    with pytest.raises(ToolError) as exc:
        run_tool_handler(get_tool("project.get"), {"project_id": other.id}, ctx)
    assert exc.value.code == "SCOPE_DENIED"


@pytest.mark.django_db
def test_document_and_workspace_tools_path_security_and_verification(
    user, project, workspace_root, workspace_demo, agent_policy, settings
):
    sync_tool_definitions()
    ctx = _ctx(user, project)
    created = run_tool_handler(
        get_tool("document.create"),
        {"workspace": "demo", "path": "docs/plan.md", "content": "# Plan\n"},
        ctx,
    )
    assert created["verified"] is True and created["created"] is True
    assert (workspace_demo / "docs" / "plan.md").read_text(encoding="utf-8") == "# Plan\n"
    # Same content idempotent, different content rejected (no overwrite).
    same = run_tool_handler(
        get_tool("document.create"),
        {"workspace": "demo", "path": "docs/plan.md", "content": "# Plan\n"},
        ctx,
    )
    assert same["idempotent"] is True
    with pytest.raises(ToolError) as exc:
        run_tool_handler(
            get_tool("document.create"),
            {"workspace": "demo", "path": "docs/plan.md", "content": "# Other\n"},
            ctx,
        )
    assert exc.value.code == "FILE_EXISTS"
    updated = run_tool_handler(
        get_tool("document.update"),
        {"workspace": "demo", "path": "docs/plan.md", "content": "# Updated\n"},
        ctx,
    )
    assert updated["verified"] is True
    read = run_tool_handler(
        get_tool("document.read"), {"workspace": "demo", "path": "docs/plan.md"}, ctx
    )
    assert read["content"] == "# Updated\n"
    listed = run_tool_handler(
        get_tool("document.list"), {"workspace": "demo", "directory": "docs"}, ctx
    )
    assert listed["files"] == ["docs/plan.md"]
    # Non-doc extension refused for document tools
    with pytest.raises(ToolError) as exc:
        run_tool_handler(
            get_tool("document.create"),
            {"workspace": "demo", "path": "docs/run.exe", "content": "x"},
            ctx,
        )
    assert exc.value.code == "DOCUMENT_FORMAT_INVALID"

    # Workspace tools
    run_tool_handler(
        get_tool("workspace.create_file"),
        {"workspace": "demo", "path": "notes/a.txt", "content": "hello"},
        ctx,
    )
    read_text = run_tool_handler(
        get_tool("workspace.read_file"), {"workspace": "demo", "path": "notes/a.txt"}, ctx
    )
    assert read_text["content"] == "hello"
    created_dir = run_tool_handler(
        get_tool("workspace.create_directory"), {"workspace": "demo", "path": "tmpdir"}, ctx
    )
    assert created_dir["created"] is True
    files = run_tool_handler(get_tool("workspace.list_files"), {"workspace": "demo"}, ctx)
    assert "notes/a.txt" in files["files"]
    updated_file = run_tool_handler(
        get_tool("workspace.update_file"),
        {"workspace": "demo", "path": "notes/a.txt", "content": "bye"},
        ctx,
    )
    assert updated_file["verified"] is True

    # Path traversal / absolute / sensitive paths
    for bad_path, expected in [
        ("../escape.md", "PATH_TRAVERSAL"),
        ("docs/../../escape.md", "PATH_TRAVERSAL"),
        ("/etc/passwd", "PATH_DENIED"),
        (".env", "PATH_DENIED"),
        ("secrets/api.key", "PATH_DENIED"),
        ("docs/.env.local", "PATH_DENIED"),
        ("docs\\..\\x.md", "PATH_INVALID"),
    ]:
        with pytest.raises(ToolError) as exc:
            run_tool_handler(
                get_tool("workspace.read_file"), {"workspace": "demo", "path": bad_path}, ctx
            )
        assert exc.value.code == expected, (bad_path, exc.value.code)

    # Symlink escape (skip only if OS refuses symlink creation).
    outside = workspace_root / "outside.txt"
    outside.write_text("secret-outside", encoding="utf-8")
    link = workspace_demo / "link_out"
    try:
        os.symlink(outside, link)
    except (OSError, NotImplementedError):
        link = None
    if link is not None:
        with pytest.raises(ToolError) as exc:
            run_tool_handler(
                get_tool("workspace.read_file"),
                {"workspace": "demo", "path": "link_out"},
                ctx,
            )
        assert exc.value.code in {"PATH_SYMLINK", "PATH_TRAVERSAL"}

    # File size limit
    settings.AGENT_MAX_FILE_BYTES = 10
    with pytest.raises(ToolError) as exc:
        run_tool_handler(
            get_tool("workspace.create_file"),
            {"workspace": "demo", "path": "big.txt", "content": "x" * 100},
            ctx,
        )
    assert exc.value.code == "FILE_TOO_LARGE"


@pytest.mark.django_db
def test_test_tools_whitelist_timeout_truncation_and_result_lookup(
    user, project, workspace_root, workspace_demo, agent_policy, settings
):
    sync_tool_definitions()
    ctx = _ctx(user, project)
    listed = run_tool_handler(get_tool("test.list_registered"), {}, ctx)
    assert any(c["command_id"] == "workspace_unittest" for c in listed["commands"])
    result = run_tool_handler(
        get_tool("test.run_registered"),
        {"workspace": "demo", "command_id": "workspace_unittest"},
        ctx,
    )
    assert result["ok"] is True and result["exit_code"] == 0
    assert "OK" in result["output"]
    assert result["passed"] is True

    # Unknown command rejected; extra model-supplied field rejected by schema.
    with pytest.raises(ToolError) as exc:
        run_tool_handler(
            get_tool("test.run_registered"),
            {"workspace": "demo", "command_id": "rm -rf /"},
            ctx,
        )
    assert exc.value.code == "COMMAND_NOT_ALLOWED"
    with pytest.raises(ToolError) as exc:
        run_tool_handler(
            get_tool("test.run_registered"),
            {"workspace": "demo", "command_id": "workspace_unittest", "argv": ["whoami"]},
            ctx,
        )
    assert exc.value.code == "INPUT_VALIDATION_FAILED"

    # Output truncation
    settings.AGENT_TEST_COMMANDS = {
        **settings.AGENT_TEST_COMMANDS,
        "big_output": {
            "label": "big",
            "argv": [sys.executable, "-c", "print('x' * 5000)"],
            "timeout_seconds": 10,
        },
        "slow": {
            "label": "slow",
            "argv": [sys.executable, "-c", "import time; time.sleep(3)"],
            "timeout_seconds": 3,
        },
    }
    tool = get_tool("test.run_registered")
    tool.max_output_bytes = 200
    tool.save(update_fields=["max_output_bytes"])
    truncated = run_tool_handler(
        tool, {"workspace": "demo", "command_id": "big_output"}, _ctx(user, project, max_output_bytes=200)
    )
    assert truncated["truncated"] is True
    assert len(truncated["output"]) <= 230
    with pytest.raises(ToolError) as exc:
        run_tool_handler(
            tool,
            {"workspace": "demo", "command_id": "slow"},
            _ctx(user, project, timeout_seconds=1),
        )
    assert exc.value.code == "TOOL_TIMEOUT"
    assert exc.value.retryable is True

    # test.get_result reads own execution only
    from apps.agent.models import ToolExecution

    run, agent_step = _dummy_run_step(user)
    execution = ToolExecution.objects.create(
        owner=user,
        agent_run=run,
        agent_step=agent_step,
        tool_definition=tool,
        idempotency_key="result-lookup-1",
        status=ToolExecution.Status.SUCCEEDED,
        output_redacted={"ok": True, "exit_code": 0},
    )
    found = run_tool_handler(get_tool("test.get_result"), {"execution_id": execution.id}, ctx)
    assert found["result"]["ok"] is True
    with pytest.raises(ToolError):
        run_tool_handler(get_tool("test.get_result"), {"execution_id": 999999}, ctx)


@pytest.mark.django_db
def test_git_readonly_tools_reject_write_operations_and_path_escape(
    user, project, workspace_root, workspace_demo, agent_policy
):
    sync_tool_definitions()
    # Initialize a real git repo inside the authorized workspace.
    subprocess.run(["git", "init", "-q"], cwd=workspace_demo, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=workspace_demo, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=workspace_demo, check=True)
    subprocess.run(["git", "add", "README.md"], cwd=workspace_demo, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=workspace_demo, check=True)
    (workspace_demo / "README.md").write_text("# Changed\n", encoding="utf-8")
    ctx = _ctx(user, project)
    status = run_tool_handler(get_tool("git.status"), {"workspace": "demo"}, ctx)
    assert status["ok"] is True and "README.md" in status["output"]
    diff = run_tool_handler(get_tool("git.diff"), {"workspace": "demo", "path": "README.md"}, ctx)
    assert "# Changed" in diff["output"]
    log = run_tool_handler(get_tool("git.log"), {"workspace": "demo", "limit": 5}, ctx)
    assert "init" in log["output"]
    branches = run_tool_handler(get_tool("git.branch_list"), {"workspace": "demo"}, ctx)
    assert branches["ok"] is True
    # Write git tools are not registered.
    for forbidden in ("git.commit", "git.push", "git.tag", "git.reset", "git.clean"):
        assert get_tool(forbidden) is None
    with pytest.raises(ToolError):
        run_tool_handler(
            get_tool("git.diff"), {"workspace": "demo", "path": "../outside.txt"}, ctx
        )
    # Invalid workspace rejected
    with pytest.raises(ToolError) as exc:
        run_tool_handler(get_tool("git.status"), {"workspace": "not-granted"}, ctx)
    assert exc.value.code == "WORKSPACE_DENIED"


@pytest.mark.django_db
def test_schema_validation_rejects_bad_inputs(user, project):
    sync_tool_definitions()
    tool = get_tool("project.get")
    with pytest.raises(ToolError) as exc:
        validate_tool_input(tool, {})
    assert exc.value.code == "INPUT_VALIDATION_FAILED"
    with pytest.raises(ToolError):
        validate_tool_input(tool, {"project_id": "not-int"})
    with pytest.raises(ToolError):
        validate_tool_input(tool, {"project_id": 1, "shell": "rm -rf /"})
