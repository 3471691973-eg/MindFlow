from __future__ import annotations

import json
import sys
import uuid

import pytest

from apps.agent.models import ToolGrant
from apps.agent.policies import create_or_update_grant, ensure_policy
from apps.agent.tools.registry import sync_tool_definitions
from apps.projects.models import Project


@pytest.fixture
def agent_policy(user):
    policy = ensure_policy(user)
    policy.allowed_projects = []
    policy.allowed_workspaces = ["demo"]
    policy.max_tool_calls = 20
    policy.max_model_calls = 8
    policy.max_retries = 2
    policy.max_replans = 2
    policy.save()
    return policy


@pytest.fixture
def workspace_root(tmp_path, settings):
    root = tmp_path / "workspaces"
    demo = root / "demo"
    (demo / "docs").mkdir(parents=True)
    (demo / "tests").mkdir(parents=True)
    (demo / "README.md").write_text("# Demo Workspace\n", encoding="utf-8")
    settings.AGENT_WORKSPACE_ROOT = str(root)
    settings.AGENT_TEST_COMMANDS = {
        "workspace_unittest": {
            "label": "工作区 unittest 白名单命令",
            "argv": [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
            "timeout_seconds": 30,
        }
    }
    (demo / "tests" / "test_pass.py").write_text(
        "import unittest\n\nclass PassTest(unittest.TestCase):\n"
        "    def test_ok(self):\n        self.assertEqual(1, 1)\n",
        encoding="utf-8",
    )
    return root


@pytest.fixture
def workspace_demo(workspace_root):
    return workspace_root / "demo"


@pytest.fixture
def project(user, agent_policy):
    return Project.objects.create(
        user=user,
        name="测试项目",
        description="M8 合成测试项目",
        goals="完成后端开发",
        keywords=["后端", "测试"],
    )


def grant_tool(
    user,
    tool_name: str,
    *,
    projects=None,
    workspaces=None,
    max_risk="L2",
    approval_mode="inherit",
    allowed_operations=None,
):
    sync_tool_definitions()
    ensure_policy(user)
    data = {
        "tool_name": tool_name,
        "allowed_projects": [p.id if hasattr(p, "id") else p for p in (projects or [])],
        "allowed_workspaces": list(workspaces or []),
        "max_risk_level": max_risk,
        "approval_mode": approval_mode,
        "allowed_operations": allowed_operations or [],
        "enabled": True,
    }
    existing = ToolGrant.objects.filter(
        owner=user, tool_definition__tool_name=tool_name
    ).first()
    if existing is not None:
        existing.delete()
    return create_or_update_grant(user, data)


def plan_payload(steps, *, goal_summary="完成目标", assumptions=None, expected="预期结果"):
    return json.dumps(
        {
            "goal_summary": goal_summary,
            "assumptions": assumptions or [],
            "expected_outcome": expected,
            "steps": steps,
        },
        ensure_ascii=False,
    )


def step(
    key,
    tool,
    input_data,
    *,
    title=None,
    deps=None,
    criteria=None,
    timeout=30,
):
    return {
        "step_key": key,
        "title": title or key,
        "description": f"执行 {tool}",
        "step_type": "tool",
        "tool_name": tool,
        "input": input_data,
        "dependencies": deps or [],
        "success_criteria": criteria or [{"type": "ok"}],
        "timeout_seconds": timeout,
    }


@pytest.fixture
def grant_all_tools(user, project, agent_policy):
    names = [
        "project.list",
        "project.get",
        "project.read_overview",
        "project.list_documents",
        "task.list",
        "task.get",
        "task.create",
        "task.update",
        "task.complete",
        "document.read",
        "document.create",
        "document.update",
        "document.list",
        "workspace.list_files",
        "workspace.read_file",
        "workspace.create_file",
        "workspace.update_file",
        "workspace.create_directory",
        "test.list_registered",
        "test.run_registered",
        "test.get_result",
        "git.status",
        "git.diff",
        "git.log",
        "git.branch_list",
    ]
    return {
        name: grant_tool(
            user,
            name,
            projects=[project],
            workspaces=["demo"],
            max_risk="L2",
        )
        for name in names
    }
