# M8 Agent 架构设计

> 日期：2026-12-15
> 状态：已实现并测试（后端自动化 + 隔离 PostgreSQL + 真实 DeepSeek 合成评测 + Android JVM/Compose UI 测试；真实钉钉 E2E 沿用 BLOCKED）

## 1. 目标与边界

M8 将 MindFlow 从“接收/理解/提取/展示”扩展为“理解目标 → 规划 → 权限/风险评估 → 选择注册工具 → Worker 执行 → 观察验证 → 重试/重规划/审批 → 总结”的自主个人 Agent MVP。

边界：

- 后端是唯一控制面与执行面；Android 只负责目标输入、计划/运行/事件展示、审批、工具授权与策略/Kill Switch 管理，不持有密钥、不自行判断最终权限、不执行工具。
- 不引入 LangChain/AutoGen/CrewAI 或新消息队列；复用 Django、DRF、PostgreSQL、DeepSeek Provider、Memory Service、Project/Task/Message 模型与现有 management command Worker 模式。
- 消息授权（采集/上传/AI）与 Agent 工具执行授权完全分离；消息授权绝不自动授予文件/任务修改/命令执行权限。
- 真实钉钉 E2E 仍受 M7.3 授权约束（BLOCKED），M8 不自动授权真实会话、不将真实聊天发送 DeepSeek；真实 DeepSeek 评测仅使用合成数据与隔离数据库。

## 2. 组件图

```text
Android Agent Center (Compose)
  ├── 首页 / 新目标 / Plan Viewer / Run 详情 / Approval Center / Tool Permissions / Agent Settings / Kill Switch
  └── AgentRepository (StateFlow) → Retrofit AgentApi
                │
Django /api/v1/agent/*
  ├── AgentRunView/Plan/Events/Executions/Actions（认证 + owner 过滤）
  ├── Approval views（批准/拒绝/过期）
  ├── Tool/ToolGrant views（默认拒绝、范围/风险/审批）
  ├── Policy / Kill Switch views（版本递增、用户级 kill switch）
  └── Overview / Triggers
                │
Agent Control Plane (apps/agent)
  ├── context.py       构建项目/任务/授权消息证据/记忆上下文（消息逐条过 M7.3 AI 授权）
  ├── planner.py       结构化计划 JSON（DeepSeek Provider 或测试注入 Fake）+ 独立 Validator + 重规划
  ├── policies.py      Policy Engine（can_execute：工具/Grant/范围/风险/自主模式/审批绑定）
  ├── approvals.py     审批绑定 tool/input_hash/policy_version/run/step；过期/撤销联动
  ├── budget.py        max_tool_calls/model_calls/tokens/execution_seconds/retries/replans + deadline
  ├── tools/
  │   ├── registry.py  25 个内置工具定义（DB 同步，模型不可创建工具）
  │   ├── workspace.py 授权工作区路径解析、穿越/符号链接/敏感文件/大小限制
  │   ├── builtins.py  project/task/document/workspace/test/git 只读工具
  │   └── executor.py  输入/输出 Schema 校验、固定 argv 子进程、超时/取消/输出截断
  ├── runtime/
  │   ├── state_machine.py  Run/Step 严格状态迁移
  │   ├── jobs.py      AgentJob DB 队列：claim(skip_locked)/lease/heartbeat/恢复/重试
  │   ├── observation.py  success_criteria 评估（非仅 HTTP 200/退出码）
  │   └── runtime.py   编排循环、工具幂等、重试、重规划、审批/取消/暂停/恢复/预算
  └── events.py / redaction.py  有序事件与脱敏
                │
PostgreSQL: agent_profiles, agent_policies, agent_tool_definitions, agent_tool_grants,
agent_runs, agent_plans, agent_steps, agent_tool_executions, agent_approvals,
agent_events, agent_jobs, agent_triggers
                │
DeepSeek Provider / Memory Service / Project/Task/Message data / 授权工作区文件系统 / 白名单测试子进程 / git 只读命令
```

## 3. Agent 运行循环

```text
POST /agent/runs（幂等、创建 AgentRun(queued) + AgentJob(advance)）
  → Worker claim job（原子领取/租约/心跳）
  → advance_run：
       queued → planning
       Context Builder（项目/任务/授权证据/记忆 + 已授权可用工具）
       Planner（JSON mode，最多 1 次自动修复；消耗 model/token 预算）
       Plan Validator（Schema/工具/参数/依赖/循环/权限/预算/deadline/副作用重复）
       persist immutable AgentPlan 版本 + AgentStep 列表
       autonomy=assist → ready（仅计划，不执行）
       否则 running：
         选取依赖已满足的待执行步骤
         Plan/Step 状态检查 → 预算/deadline/取消/Kill Switch 检查
         Policy Engine + 审批查找（hash/policy_version/过期）
           需要审批 → ApprovalRequest(pending) + ToolExecution(waiting) + run waiting_approval
         创建/复用 ToolExecution（幂等键 run+plan+step+tool+input）
         执行固定工具 Handler（输入/输出 Schema 校验、超时/取消/截断）
         记录 output_redacted / 状态
         Observation 按 success_criteria 判断步骤成功
           成功 → step succeeded → 继续
           可重试失败 → step retry（同一 ToolExecution attempts+1，预算允许）
           不可重试/重试耗尽 → step failed → 预算允许则 replan（新 Plan 版本，不重复已成功副作用步骤）
         全部成功 → run completed + 汇总 result + 写入一条简洁经验到现有 Memory Service
         预算/截止/权限/Kill Switch 终止 → failed/expired/cancelled
```

## 4. Worker 与恢复机制

- `AgentJob` 为 PostgreSQL DB-backed 队列，`job_type=advance`，payload 可含 `mode=replan`。
- `claim_job` 使用事务 + `SELECT FOR UPDATE SKIP LOCKED`，记录 `attempts`、`lease_owner`、`lease_expires_at`、`heartbeat_at`；`--lease-seconds` 可配。
- `recover_expired_jobs` 将租约过期任务重新排队（达到 max_attempts 标记 failed）；Worker 启动处理前调用。
- 步骤在执行中被 Worker 丢失：下次领取时 `_next_action` 将 running step 恢复为 pending，并将其 RUNNING ToolExecution 标记 failed `WORKER_LOST`，复用幂等键重新执行；Task create 使用确定性 `client_request_id`、文件创建/更新采用读回验证/幂等检查，避免重复副作用。
- 取消：`cancel_run` 标记 Run/Step/Approval/Job 为 cancelled；工具执行期间 `cancel_check` 每 0.2s 轮询 Run 状态，白名单测试子进程会被终止（真实进程取消已测试）；不可安全中断的已发生副作用保留状态与审计，不假装回滚。
- 暂停/恢复：pause 取消队列任务并停止进行中的子进程（Run paused）；resume 将 running 步骤重置 pending、重新入队并可继续执行；Assist 模式仅规划。

## 5. 状态机

- AgentRun：`queued → planning → ready/running/failed/cancelled/paused/expired`；`running ↔ waiting_approval/retrying/paused/planning`；`waiting_approval → running/failed/cancelled/expired`；`retrying → running/failed/cancelled/paused/planning`；终态 `completed/failed/cancelled/expired` 不再迁移。新增 `paused` 以支持 M8 暂停/恢复要求。
- AgentStep：`pending → running/waiting_approval/skipped/cancelled/failed`；`running → succeeded/failed/pending/waiting_approval/cancelled`；`waiting_approval → pending/running/failed/cancelled`；`failed → pending（重试）/cancelled`；`succeeded/skipped/cancelled` 终态。
- 所有关键状态更新在事务与行锁下进行；非法转换返回 `AGENT_RUN_STATE_INVALID`（409）。

## 6. 审批与幂等

- 审批绑定：owner、agent_run、agent_step、tool_name、`input_json`、`input_hash`（canonical JSON SHA-256）、`policy_version`、expires_at。
- 批准时再次校验当前 Policy/Grant/范围（Kill Switch/撤销会拒绝）；执行时 `_find_valid_approval` 重新核对 run/step/tool/input_hash/input_json/policy_version/过期/状态；任一变化旧审批失效并创建新审批。
- 拒绝：Step failed `APPROVAL_REJECTED`，Run failed，待执行步骤取消，不执行工具且不可再次批准。
- 工具幂等：`ToolExecution.idempotency_key = sha256(owner:run:plan:step_key:tool:input_hash)`；成功执行重放直接返回已存结果不重复调用；失败/取消可复用同一行重试（attempts++）；`task.create` 使用基于幂等键的 UUIDv5 `client_request_id` 防重复 Task。
- 预算：执行前检查；模型调用先扣次数再调用并记录 tokens；工具调用前扣次数；重试/重规划扣对应预算；超限终止并记录错误码（`AGENT_BUDGET_EXCEEDED`/`AGENT_DEADLINE_EXCEEDED`）。

## 7. 上下文与记忆

- Context Builder 读取用户自有项目/任务、M7 `retrieve_evidence` 消息证据（逐条检查：会话来源必须 `is_ai_analysis_allowed`，即采集+上传+AI 有效授权）、现有 Memory 检索（自动遵循 memory off/never_mention 等既有规则）。
- 上下文保留来源引用 `sources.project_ids/task_ids/message_ids/memory_ids/skipped_refs`；被拒绝的显式会话引用记入 `skipped_refs`。
- Planner 的“可用工具”仅列出当前用户有效未撤销未过期 Grant 对应的启用工具；不向模型暴露未授权工具名称（系统提示与上下文一致）。
- 完成时调用现有 `apps.memory.services.write.create_entry` 写入一条简洁经验（失败/只读/关闭时静默跳过，不影响运行完成）。

## 8. 工具执行隔离与限制

- 所有工具由服务端注册（25 个），无自由 Python/Shell 执行；`test.run_registered` 仅接受白名单 `command_id`，服务端映射到固定 argv，`shell=False`，cwd 限定授权工作区，超时/取消/输出截断，环境变量白名单脱敏。
- 文件工具使用受控路径解析：工作区名/目录名白名单根目录、禁止绝对路径/`..`/反斜杠/符号链接/`.git`/`.env`/密钥后缀；UTF-8 大小限制（默认 200KB）；写入后读回验证。
- git 工具只允许 status/diff/log/branch_list；未注册 commit/push/tag/reset/clean（测试验证 unknown tool 拒绝）。
- **隔离级别说明**：当前是“同机独立 Worker 进程 + 最小权限子进程执行（固定 argv、脱敏环境、独立临时 HOME/TMP、进程树终止、超时/取消、路径 Allowlist；POSIX 下设置 RLIMIT_CPU/FSIZE/AS/NOFILE）”，**不是容器/OS 级沙箱**；生产需按 `docs/deployment/systemd/mindflow-agent-worker.service` 配置独立低权限用户与 systemd sandbox，并实测验证。详见 `M8_6_EXECUTION_SECURITY_REPORT.md` 与 Known Issues。

## 9. M8.6 加固变更

- 审批绑定补充 Plan 版本、Grant 身份与 Grant 版本（迁移 `agent.0002`）；Grant 更新/撤销递增 `version`；旧审批在参数/Plan/Grant/Policy 变化后失效。
- Worker：心跳线程续租 + advance/写回 lease fencing（旧租约 Worker 不写结果）；取消/Kill Switch 同步标记活跃 Execution CANCELLED；崩溃窗口由幂等键/读回复读恢复。
- 子进程：POSIX 新会话进程组终止、Windows taskkill /T/F 进程树终止、每次执行隔离临时 HOME/TMP、POSIX rlimit 软/硬限制、输出/文件/超时/预算限制。
- 评测：42 固定 Fake 场景 + 5 真实 DeepSeek 合成场景，指标扩展（Plan Schema 合法率、未授权上下文泄漏、P50/P95、token 拆分、费用估算开关等）。
