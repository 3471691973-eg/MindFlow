"""Built-in agent tool catalog and DB-backed ToolDefinition sync."""

from __future__ import annotations

from ..models import ToolDefinition

_OBJ = {"type": "object", "properties": {}, "additionalProperties": False}
_WS = {"type": "string", "minLength": 1, "maxLength": 64, "pattern": r"^[A-Za-z0-9_.-]{1,64}$"}
_PATH = {"type": "string", "minLength": 1, "maxLength": 240}
_CONTENT = {"type": "string", "maxLength": 200000}
_OUT = {"type": "object", "properties": {"ok": {"type": "boolean"}}, "required": ["ok"]}


def _schema(properties: dict, required: list[str] | None = None):
    result = {"type": "object", "properties": properties, "additionalProperties": False}
    if required:
        result["required"] = required
    return result


TOOL_CATALOG = [
    {
        "tool_name": "project.list",
        "display_name": "项目列表",
        "description": "列出当前用户被授权范围内的项目。",
        "category": "project",
        "risk_level": "L0",
        "input_schema": _schema({"limit": {"type": "integer", "minimum": 1, "maximum": 100}}),
        "output_schema": _OUT,
    },
    {
        "tool_name": "project.get",
        "display_name": "读取项目",
        "description": "读取一个授权项目的详情。",
        "category": "project",
        "risk_level": "L0",
        "input_schema": _schema({"project_id": {"type": "integer", "minimum": 1}}, ["project_id"]),
        "output_schema": _OUT,
    },
    {
        "tool_name": "project.read_overview",
        "display_name": "读取项目概览",
        "description": "读取项目信息、任务状态统计与最近任务，用于规划。",
        "category": "project",
        "risk_level": "L0",
        "input_schema": _schema({"project_id": {"type": "integer", "minimum": 1}}, ["project_id"]),
        "output_schema": _OUT,
    },
    {
        "tool_name": "project.list_documents",
        "display_name": "项目文档列表",
        "description": "列出授权工作区内指定目录下的文本/Markdown 文档。",
        "category": "project",
        "risk_level": "L0",
        "input_schema": _schema(
            {
                "project_id": {"type": "integer", "minimum": 1},
                "workspace": _WS,
                "directory": {"type": "string", "maxLength": 200},
            },
            ["project_id", "workspace"],
        ),
        "output_schema": _OUT,
    },
    {
        "tool_name": "task.list",
        "display_name": "任务列表",
        "description": "列出授权项目内的任务，可按状态筛选。",
        "category": "task",
        "risk_level": "L0",
        "input_schema": _schema(
            {
                "project_id": {"type": "integer", "minimum": 1},
                "status": {
                    "type": "string",
                    "enum": ["suggested", "todo", "doing", "done", "cancelled"],
                },
                "limit": {"type": "integer", "minimum": 1, "maximum": 100},
            }
        ),
        "output_schema": _OUT,
    },
    {
        "tool_name": "task.get",
        "display_name": "读取任务",
        "description": "读取一个任务的详情。",
        "category": "task",
        "risk_level": "L0",
        "input_schema": _schema({"task_id": {"type": "integer", "minimum": 1}}, ["task_id"]),
        "output_schema": _OUT,
    },
    {
        "tool_name": "task.create",
        "display_name": "创建任务",
        "description": "在授权项目内创建任务（幂等）。",
        "category": "task",
        "risk_level": "L2",
        "requires_approval": False,
        "input_schema": _schema(
            {
                "title": {"type": "string", "minLength": 1, "maxLength": 200},
                "description": {"type": "string", "maxLength": 2000},
                "project_id": {"type": "integer", "minimum": 1},
                "priority": {"type": "string", "enum": ["low", "medium", "high"]},
                "due_expression": {"type": "string", "maxLength": 200},
            },
            ["title", "project_id"],
        ),
        "output_schema": _OUT,
    },
    {
        "tool_name": "task.update",
        "display_name": "更新任务",
        "description": "更新授权项目内任务的标题、描述、优先级或状态。",
        "category": "task",
        "risk_level": "L2",
        "input_schema": _schema(
            {
                "task_id": {"type": "integer", "minimum": 1},
                "title": {"type": "string", "minLength": 1, "maxLength": 200},
                "description": {"type": "string", "maxLength": 2000},
                "priority": {"type": "string", "enum": ["low", "medium", "high"]},
                "status": {"type": "string", "enum": ["suggested", "todo", "doing", "done", "cancelled"]},
            },
            ["task_id"],
        ),
        "output_schema": _OUT,
    },
    {
        "tool_name": "task.complete",
        "display_name": "完成任务",
        "description": "将授权项目内处于 todo/doing 的任务标记为完成。",
        "category": "task",
        "risk_level": "L2",
        "input_schema": _schema({"task_id": {"type": "integer", "minimum": 1}}, ["task_id"]),
        "output_schema": _OUT,
    },
    {
        "tool_name": "document.read",
        "display_name": "读取文档",
        "description": "读取授权工作区内的 Markdown/文本文档。",
        "category": "document",
        "risk_level": "L0",
        "input_schema": _schema({"workspace": _WS, "path": _PATH}, ["workspace", "path"]),
        "output_schema": _OUT,
    },
    {
        "tool_name": "document.create",
        "display_name": "创建文档",
        "description": "在授权工作区创建 Markdown/文本文档（不覆盖已有文件，写入后读回验证）。",
        "category": "document",
        "risk_level": "L1",
        "input_schema": _schema(
            {"workspace": _WS, "path": _PATH, "content": _CONTENT},
            ["workspace", "path", "content"],
        ),
        "output_schema": _OUT,
    },
    {
        "tool_name": "document.update",
        "display_name": "更新文档",
        "description": "更新授权工作区内已有 Markdown/文本文档（写入后读回验证）。",
        "category": "document",
        "risk_level": "L2",
        "input_schema": _schema(
            {"workspace": _WS, "path": _PATH, "content": _CONTENT},
            ["workspace", "path", "content"],
        ),
        "output_schema": _OUT,
    },
    {
        "tool_name": "document.list",
        "display_name": "文档列表",
        "description": "列出授权工作区内目录下的文档。",
        "category": "document",
        "risk_level": "L0",
        "input_schema": _schema(
            {"workspace": _WS, "directory": {"type": "string", "maxLength": 200}},
            ["workspace"],
        ),
        "output_schema": _OUT,
    },
    {
        "tool_name": "workspace.list_files",
        "display_name": "工作区文件列表",
        "description": "列出授权工作区内目录中的安全文件路径。",
        "category": "workspace",
        "risk_level": "L0",
        "input_schema": _schema(
            {"workspace": _WS, "directory": {"type": "string", "maxLength": 200}},
            ["workspace"],
        ),
        "output_schema": _OUT,
    },
    {
        "tool_name": "workspace.read_file",
        "display_name": "读取工作区文件",
        "description": "读取授权工作区内文本文件。",
        "category": "workspace",
        "risk_level": "L0",
        "input_schema": _schema({"workspace": _WS, "path": _PATH}, ["workspace", "path"]),
        "output_schema": _OUT,
    },
    {
        "tool_name": "workspace.create_file",
        "display_name": "创建工作区文件",
        "description": "在授权工作区创建文本文件（不覆盖已有文件）。",
        "category": "workspace",
        "risk_level": "L1",
        "input_schema": _schema(
            {"workspace": _WS, "path": _PATH, "content": _CONTENT},
            ["workspace", "path", "content"],
        ),
        "output_schema": _OUT,
    },
    {
        "tool_name": "workspace.update_file",
        "display_name": "更新工作区文件",
        "description": "更新授权工作区内已有文本文件。",
        "category": "workspace",
        "risk_level": "L2",
        "input_schema": _schema(
            {"workspace": _WS, "path": _PATH, "content": _CONTENT},
            ["workspace", "path", "content"],
        ),
        "output_schema": _OUT,
    },
    {
        "tool_name": "workspace.create_directory",
        "display_name": "创建工作区目录",
        "description": "在授权工作区内创建目录。",
        "category": "workspace",
        "risk_level": "L1",
        "input_schema": _schema({"workspace": _WS, "path": _PATH}, ["workspace", "path"]),
        "output_schema": _OUT,
    },
    {
        "tool_name": "test.list_registered",
        "display_name": "已登记测试列表",
        "description": "列出后端预先登记的白名单测试命令。",
        "category": "test",
        "risk_level": "L0",
        "input_schema": _OBJ,
        "output_schema": _OUT,
    },
    {
        "tool_name": "test.run_registered",
        "display_name": "运行白名单测试",
        "description": "在授权工作区运行预先登记的固定测试命令（不接受自由命令）。",
        "category": "test",
        "risk_level": "L1",
        "input_schema": _schema(
            {"workspace": _WS, "command_id": {"type": "string", "minLength": 1, "maxLength": 80}},
            ["workspace", "command_id"],
        ),
        "output_schema": _OUT,
    },
    {
        "tool_name": "test.get_result",
        "display_name": "测试结果",
        "description": "读取本人某次工具执行（测试）的结果。",
        "category": "test",
        "risk_level": "L0",
        "input_schema": _schema({"execution_id": {"type": "integer", "minimum": 1}}, ["execution_id"]),
        "output_schema": _OUT,
    },
    {
        "tool_name": "git.status",
        "display_name": "Git 状态",
        "description": "只读查看授权工作区的 Git 状态。",
        "category": "git",
        "risk_level": "L0",
        "input_schema": _schema({"workspace": _WS}, ["workspace"]),
        "output_schema": _OUT,
    },
    {
        "tool_name": "git.diff",
        "display_name": "Git 差异",
        "description": "只读查看授权工作区的 Git diff（可选路径）。",
        "category": "git",
        "risk_level": "L0",
        "input_schema": _schema(
            {"workspace": _WS, "path": {"type": "string", "maxLength": 240}}, ["workspace"]
        ),
        "output_schema": _OUT,
    },
    {
        "tool_name": "git.log",
        "display_name": "Git 日志",
        "description": "只读查看授权工作区最近提交。",
        "category": "git",
        "risk_level": "L0",
        "input_schema": _schema(
            {"workspace": _WS, "limit": {"type": "integer", "minimum": 1, "maximum": 50}},
            ["workspace"],
        ),
        "output_schema": _OUT,
    },
    {
        "tool_name": "git.branch_list",
        "display_name": "Git 分支列表",
        "description": "只读列出授权工作区的本地分支。",
        "category": "git",
        "risk_level": "L0",
        "input_schema": _schema({"workspace": _WS}, ["workspace"]),
        "output_schema": _OUT,
    },
]


def sync_tool_definitions() -> list[ToolDefinition]:
    result = []
    for item in TOOL_CATALOG:
        defaults = {
            "display_name": item["display_name"],
            "description": item["description"],
            "category": item["category"],
            "input_schema": item["input_schema"],
            "output_schema": item["output_schema"],
            "risk_level": item["risk_level"],
            "enabled": True,
            "timeout_seconds": item.get("timeout_seconds", 30),
            "max_output_bytes": item.get("max_output_bytes", 65536),
            "idempotent": item.get("idempotent", True),
            "requires_approval": item.get("requires_approval", False),
            "version": item.get("version", "1"),
        }
        obj, created = ToolDefinition.objects.update_or_create(
            tool_name=item["tool_name"], defaults=defaults
        )
        result.append(obj)
    return result


def get_tool(tool_name: str) -> ToolDefinition | None:
    sync_tool_definitions()
    return ToolDefinition.objects.filter(tool_name=tool_name).first()


__all__ = ["TOOL_CATALOG", "sync_tool_definitions", "get_tool", "ToolDefinition"]
