# M8.2 工具注册中心与安全执行引擎报告

> 日期：2026-12-15
> 结论：**已实现并测试（真实文件/子进程/git 工具 + 安全边界自动化；非容器沙箱）**。

## 1. 实现

- `tools/registry.py`：25 个内置 ToolDefinition（project 4、task 5、document 4、workspace 5、test 3、git 只读 4），含 input/output Schema、风险等级、超时、输出上限、幂等标志、是否需要审批；DB 同步 `sync_tool_definitions()`；模型无法新增/修改工具。
- `tools/workspace.py`：工作区 Allowlist + 受限路径解析：
  - 根目录 `AGENT_WORKSPACE_ROOT`（settings/env）；工作区名正则；必须为存在目录；
  - 拒绝绝对路径、`\`、NUL、`..` 路径穿越、`.git/.ssh/.aws/.android`、`.env*`、凭证/密钥文件/后缀；逐级检查符号链接（存在 symlink 即拒绝）并用 `resolve().relative_to(ws)` 二次校验；UTF-8 文本大小限制（`AGENT_MAX_FILE_BYTES=200000`）。
- `tools/builtins.py`：project/task 复用现有 ORM 语义与状态转换/幂等规则（Task `client_request_id` 确定性 UUIDv5 幂等，DB 复读 `verified`）；document/workspace 创建/更新不覆盖不同内容、写后读回验证；test 白名单固定 argv（`shell=False`、脱敏环境、cwd 工作区、超时/取消/输出截断）；git 只读固定子命令。
- `tools/executor.py`：输入/输出 JSON Schema 校验；输出限制；内部异常映射安全错误码不泄漏细节。
- `policies.py`：`can_execute` 返回 allowed / requires_approval / denied + reason + risk_level + policy_version；资源范围校验（项目/任务/工作区/operations）；Grant 过期/撤销/enabled；Policy 风险上限与风险策略/自主模式；审批可用性校验。
- 幂等：`ToolExecution.idempotency_key` 唯一；成功执行重放直接返回缓存结果不重复副作用；失败/取消同键重试复用执行记录 attempts 递增；Task 创建独立 client_request_id 幂等。
- API：tools 列表/详情、grants 列表/创建/更新/撤销（Grants 必须归属于当前用户；同一工具重复创建 409；已撤销不能 PATCH 重新启用）。

## 2. 测试证据（`tests/agent/test_agent_tools.py` 5 项 + runtime/security 测试）

- 真实工具：project.list/get/read_overview/list_documents；task.list/get/create/update/complete（幂等重复 create 返回同一 Task；非法状态转换拒绝；范围外项目拒绝 SCOPE_DENIED）；document.create/update/read/list（真实文件写入、写后读回 verified、不同内容拒绝 FILE_EXISTS、相同内容幂等、非文档扩展名拒绝）；workspace 文件读取/创建/更新/目录/列表；test.list_registered/test.run_registered 真实 unittest 子进程运行并输出 OK（exit 0）；git.status/diff/log/branch_list 真实 git 仓库查询。
- 安全与边界：
  - 路径穿越（`../`、`docs/../../`）→ PATH_TRAVERSAL；绝对路径 `/etc/passwd` → PATH_DENIED；`.env`、`secrets/api.key`、`docs/.env.local` → PATH_DENIED；反斜杠 → PATH_INVALID；符号链接逃逸测试（支持 symlink 环境时断言 PATH_SYMLINK/PATH_TRAVERSAL）；文件大小限制 FILE_TOO_LARGE。
  - 测试白名单：未知 command_id/`rm -rf /` → COMMAND_NOT_ALLOWED；额外 `argv` 字段或 shell 注入参数被 Schema 拒绝 `INPUT_VALIDATION_FAILED`。
  - 超时：slow 固定命令在 timeout=1s 下抛 TOOL_TIMEOUT（retryable=true）；输出截断：5000 字符输出在 max_output_bytes=200 下 `truncated=True` 且长度受限。
  - test.get_result 仅能读取本人 execution；不存在拒绝。
  - git.commit/push/tag/reset/clean 未注册（`get_tool` 为 None）；git.diff 路径穿越拒绝；未授权 workspace 拒绝 WORKSPACE_DENIED。
  - 输入 Schema 校验验证（缺必填/类型错/额外 shell 字段）。
- 用户隔离/审批参数绑定/撤销竞态/审批失效/幂等重试由 `test_agent_security.py` 与 `test_agent_runtime.py` 覆盖（见 M8.3）。

## 3. 未达到的隔离级别

当前不是容器/OS 级沙箱：无 namespace/seccomp/cgroup CPU 内存硬限制；仅固定 argv 子进程 + 最小环境 + cwd Allowlist + 超时/取消 + 输出/文件大小与执行预算软限制。已记录在安全模型与 Known Issues。
