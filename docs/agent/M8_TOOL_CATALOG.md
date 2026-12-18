# M8 Tool Catalog（内置注册工具 25 个）

> 日期：2026-12-15
> 注册位置：`backend/apps/agent/tools/registry.py`（TOCATALOG 由服务端维护，启动/访问时同步至 `agent_tool_definitions`）。
> 默认拒绝：无有效 ToolGrant 一律拒绝；风险由后端 ToolDefinition 固定，模型不可修改/创建工具。

## 范围规则

- `project`/`task` 类：Grant 必须设置非空 `allowed_projects`；目标 `project_id` 必须在其中；`task_id` 所属项目必须在其中。
- `document`/`workspace`/`test`/`git` 类：Grant 必须设置非空 `allowed_workspaces`；输入 `workspace` 必须属于其中；工作区目录位于 `AGENT_WORKSPACE_ROOT`。
- `allowed_operations` 非空时只允许列出的 tool_name。
- 所有工具输入/输出经 JSON Schema 校验；输出含 `ok` 布尔值。

## 工具清单

| 工具名 | 分类 | 风险 | 默认审批 | 输入（必填*） | 关键行为/输出 | 幂等/验证 |
| --- | --- | --- | --- | --- | --- | --- |
| `project.list` | project | L0 | 按策略（自动） | `limit?` | 返回授权项目列表 | 只读 |
| `project.get` | project | L0 | 自动 | `project_id*` | 项目详情 | 只读、owner+范围校验 |
| `project.read_overview` | project | L0 | 自动 | `project_id*` | 项目信息+任务状态统计+最多 10 个未完成任务 | 只读 |
| `project.list_documents` | project | L0 | 自动 | `project_id*`, `workspace*`, `directory?` | 列出工作区内 .md/.markdown/.txt 文档 | 只读、路径安全 |
| `task.list` | task | L0 | 自动 | `project_id?`, `status?`, `limit?` | 授权项目内任务列表 | 只读、按授权项目过滤 |
| `task.get` | task | L0 | 自动 | `task_id*` | 任务详情 | 只读 |
| `task.create` | task | L2 | supervised 需审批 | `title*`, `project_id*`, `description?`, `priority?`, `due_expression?` | 创建 `todo` 任务；输出 task + `verified`（DB 复读）；使用确定性 UUIDv5 `client_request_id` 幂等 | 重复调用返回同任务，不重复创建 |
| `task.update` | task | L2 | supervised 需审批 | `task_id*`, `title?`, `description?`, `priority?`, `status?` | 更新字段/合法状态转换（同 API 规则）；输出 verified | 状态不合法拒绝 `TASK_STATE_INVALID` |
| `task.complete` | task | L2 | supervised 需审批 | `task_id*` | todo/doing→done（已 done 幂等）；输出 verified | 幂等 |
| `document.read` | document | L0 | 自动 | `workspace*`, `path*` | 读取 .md/.markdown/.txt UTF-8 文档；输出 content（输出上限截断） | 路径安全/大小限制 |
| `document.create` | document | L1 | 自动（Grant 上限≥L1） | `workspace*`, `path*`, `content*` | 仅允许 .md/.markdown/.txt；不覆盖已有不同内容（`FILE_EXISTS`）；相同内容幂等；写入后读回验证 `verified=true` | 幂等/读回验证 |
| `document.update` | document | L2 | supervised 需审批 | `workspace*`, `path*`, `content*` | 更新已有文档并读回验证 | 读回验证 |
| `document.list` | document | L0 | 自动 | `workspace*`, `directory?` | 列出文档路径（最多 100） | 只读 |
| `workspace.list_files` | workspace | L0 | 自动 | `workspace*`, `directory?` | 列出工作区安全文件路径（排除敏感/符号链接，最多 100） | 只读 |
| `workspace.read_file` | workspace | L0 | 自动 | `workspace*`, `path*` | 读取 UTF-8 文本文件，大小/输出限制 | 路径安全 |
| `workspace.create_file` | workspace | L1 | 自动 | `workspace*`, `path*`, `content*` | 创建文本文件，不覆盖已有不同内容，自动创建安全父目录，读回验证 | 幂等/读回验证 |
| `workspace.update_file` | workspace | L2 | supervised 需审批 | `workspace*`, `path*`, `content*` | 更新已有文件并读回验证 | 读回验证 |
| `workspace.create_directory` | workspace | L1 | 自动 | `workspace*`, `path*` | 在工作区内创建目录（已存在幂等） | 幂等 |
| `test.list_registered` | test | L0 | 自动 | `{}` | 列出 settings.AGENT_TEST_COMMANDS 中白名单 command_id/label/timeout | 只读 |
| `test.run_registered` | test | L1 | 自动 | `workspace*`, `command_id*` | 仅白名单固定 argv，`shell=False`、脱敏环境、超时/取消/输出截断；输出 `exit_code/output/passed/truncated/ok` | 真实子进程执行 |
| `test.get_result` | test | L0 | 自动 | `execution_id*` | 读取本人某次 ToolExecution 结果 | owner 校验 |
| `git.status` | git | L0 | 自动 | `workspace*` | `git status --short --branch` 只读 | 只读 |
| `git.diff` | git | L0 | 自动 | `workspace*`, `path?` | `git diff --no-color -- <safe path>` | 只读、路径校验 |
| `git.log` | git | L0 | 自动 | `workspace*`, `limit?`（1-50） | `git log --oneline -n N` | 只读 |
| `git.branch_list` | git | L0 | 自动 | `workspace*` | `git branch --list --format=%(refname:short)` | 只读 |

## 明确未注册（禁止）的能力

`git.commit`、`git.push`、`git.tag`、`git.reset`、`git.clean`、任意 shell/exec/python 脚本执行、文件删除、部署、外部消息发送、权限/凭据修改。模型输出这些工具名会被 Plan Validator 以“未知或未启用工具/权限校验失败”拒绝，不会执行（已测试）。

## 测试执行白名单（默认配置）

`AGENT_TEST_COMMANDS` 默认：
- `workspace_unittest`：`[sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"]`，在授权工作区 cwd 运行，timeout 60s。可通过 settings 扩展固定命令（仅服务端运维配置，模型不可传入命令文本/argv）。

## 成功条件（success_criteria）类型

- `{"type":"ok"}`
- `{"type":"exit_code","equals":0}`
- `{"type":"field_equals","field":"verified","value":true}`
- `{"type":"output_contains","value":"OK"}` / `output_not_contains`
- `{"type":"non_empty","field":"content"|"task"|...}`
- `{"type":"min_count","field":"projects","value":1}`

Observation 引擎在工具执行后重新评估 criteria；未满足不会把 Step 标记成功（测试执行非零即使进程运行也判失败并可重试）。
