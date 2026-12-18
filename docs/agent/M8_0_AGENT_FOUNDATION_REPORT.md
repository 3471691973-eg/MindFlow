# M8.0 Agent 基础架构与安全控制底座报告

> 日期：2026-12-15
> 结论：**已实现并测试（后端自动化 + 隔离 PostgreSQL）**；未对开发库执行迁移。

## 1. 实现内容

- 新 Django app：`apps.agent`（已加入 `INSTALLED_APPS`，URL 前缀 `/api/v1/agent/`）。
- 数据模型（12 表）：`AgentProfile`、`AgentPolicy`、`ToolDefinition`、`ToolGrant`、`AgentRun`、`AgentPlan`、`AgentStep`、`ToolExecution`、`ApprovalRequest`、`AgentEvent`、`AgentJob`、`AgentTrigger`（详见 `M8_DATABASE_DESIGN.md`）。
- 迁移：`backend/apps/agent/migrations/0001_initial.py`（生成方式 `manage.py makemigrations agent`；`makemigrations --check --dry-run` 无变更）。
- 状态机：`runtime/state_machine.py` 严格校验 Run/Step 合法迁移；非法转换抛 `AGENT_RUN_STATE_INVALID`（409）。
- 权限底座：`policies.py` 默认拒绝未授权工具；Policy/Grant/范围/风险/审批判断；`ToolGrant` 创建/更新/撤销 API。
- 事件：`events.py` 事务内 `select_for_update` 生成每 Run 递增 `sequence`，payload 经 `redact` 截断/脱敏；唯一约束 `(agent_run, sequence)`。
- 审批：`approvals.py` 审批记录绑定 run/step/tool/input_hash/policy_version/expires_at；批准/拒绝/过期/撤销联动。
- 异步：`AgentJob` DB 队列 + `runtime/jobs.py`（`enqueue_run_job`、`claim_job` 用 `select_for_update(skip_locked=True)`、`heartbeat_job`、`finish_job`、`fail_job`、`recover_expired_jobs`、`cancel_run_jobs`）。
- Worker：`python manage.py run_agent_worker [--once --limit N] [--loop --sleep S] [--worker-id ID] [--lease-seconds N]`；租约默认 120s；优雅循环退出。
- API 基础：`/overview`、`/runs` 创建/列表/详情、cancel/pause/resume/replan、plan/events/executions、approvals、tools/tool-grants、policy/kill-switch、triggers。
- 用户隔离：全部查询 owner 过滤，跨用户 Run/Approval/Grant 404；`Idempotency-Key`/body `idempotency_key` 幂等创建 Run；AgentProfile `max_concurrent_runs` 限制并发。
- Kill Switch：`POST /agent/kill-switch` 开启后取消活跃 Run/Step/Approval/Job 并阻止新 Run/批准/执行。
- 新增错误码 17 个（见 API 设计）。

## 2. 验证与证据

| 验证项 | 测试/证据 |
| --- | --- |
| 创建/获取/列表 Run、用户隔离、幂等创建 | `tests/agent/test_agent_foundation.py::test_create_get_list_and_idempotency_and_cross_user_isolation` |
| 状态机合法/非法转换 | `test_state_machine_rejects_illegal_transitions` |
| Policy 默认/更新/版本递增/Kill Switch | `test_policy_api_defaults_update_and_kill_switch` |
| Tool Grant 默认拒绝/CRUD/范围校验/撤销 | `test_tool_grant_default_deny_crud_scope_validation_and_revoke` |
| Worker Job 原子领取/心跳/租约过期恢复/重试 | `test_worker_job_claim_heartbeat_and_lease_recovery` |
| 取消阻止后续规划与模型调用、终态拒绝再次取消 | `test_cancel_prevents_planning_and_model_call` |
| 暂停/恢复与状态校验 | `test_pause_and_resume_run_with_plan` |
| Worker 命令端到端领取执行（下一阶段集成） | `test_worker_command_processes_queued_run_and_apis_show_plan_events`（M8.3） |
| 跨用户审批 404 | `test_supervised_l2_requires_approval_and_approve_executes_once` |
| 审批绑定/批准/拒绝/过期/撤销 | `test_agent_security.py` 8 项 |

- 迁移验证（隔离库 `mindflow_m8_eval`）：fresh migrate 成功；`migrate agent zero` 回滚成功（`agent_runs` 不存在）；`migrate agent 0001` 重迁成功（`agent_runs`/`agent_jobs` 恢复）。
- 开发库：**未迁移**（M7.3 已有 8 项 pending + M8 `agent.0001` 共 9 项；需用户批准后按备份/演练流程执行）。

## 3. 已知限制

- 单 Run 串行推进（行锁）；多 Worker 并行处理不同 Run，未做多实例压力测试。
- 暂停/恢复为 M8 扩展状态（任务书状态列表未列 paused，但功能要求暂停/恢复；已写入状态机与文档）。
- Worker 在模型调用/子进程执行期间只在任务开始/结束时更新心跳，lease 默认 120s 大于常规模型/工具超时；若配置更长工具超时需同步增大 lease。
