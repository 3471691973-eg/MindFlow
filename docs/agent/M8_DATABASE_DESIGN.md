# M8 Agent 数据库设计

> 日期：2026-12-15
> 迁移：`backend/apps/agent/migrations/0001_initial.py`（新 app `agent`）
> 状态：**未对开发数据库执行迁移**。隔离库 `mindflow_m8_eval` 已验证 fresh migrate、`migrate agent zero` 回滚（表移除）、`migrate agent 0001` 重迁（表恢复）。

## 1. 新增表（12 张）

| 表 | 目的 | 关键字段/约束 |
| --- | --- | --- |
| `agent_profiles` | 用户 Agent 基础配置（OneToOne owner） | enabled、autonomy_mode（assist/supervised/autonomous）、max_concurrent_runs |
| `agent_policies` | 用户执行策略（OneToOne owner，带 version） | enabled、autonomy_mode、default_risk_policy（approve_all/auto_low/approve_high/deny_high）、max_risk_level、max_tool_calls、max_model_calls、max_total_tokens、max_execution_seconds、max_retries、max_replans、allowed_projects JSON、allowed_workspaces JSON、proactive_enabled、kill_switch、version；CHECK 约束枚举 |
| `agent_tool_definitions` | 内置工具注册定义（服务端维护，模型不可创建） | tool_name unique、category、input_schema/output_schema JSON、risk_level L0-L3、enabled、timeout_seconds、max_output_bytes、idempotent、requires_approval、version |
| `agent_tool_grants` | 用户工具授权 | owner+tool_definition 唯一；enabled、allowed_projects/workspaces/operations JSON、max_risk_level、approval_mode（inherit/always/auto）、expires_at、revoked_at；CHECK 约束 |
| `agent_runs` | 一次 Agent 运行 | owner、goal、status（queued/planning/ready/running/paused/waiting_approval/retrying/completed/failed/cancelled/expired）、autonomy_mode、trigger、context_refs、policy_snapshot、risk_level、plan_version、idempotency_key（owner 内条件唯一）、execution_budget/budget_used JSON、deadline、retry_count、replan_count、current_step、result/error JSON、时间戳、version；索引 owner+status / owner+created_at |
| `agent_plans` | 计划版本（不可覆盖，保留历史） | agent_run、version（run 内唯一）、goal_summary、plan_json、assumptions、expected_outcome、risk_assessment、created_by、is_active、created_at |
| `agent_steps` | 计划执行步骤 | plan+step_key 唯一；sequence、title/description、step_type、status、dependencies JSON、tool_name、input_json、output_json、success_criteria JSON、risk_level、retry_count、max_retries、timeout_seconds、started_at/completed_at、error JSON、version、updated_at；CHECK status；索引 agent_run+status |
| `agent_tool_executions` | 实际工具调用审计/幂等 | idempotency_key unique、owner、agent_run、agent_step、tool_definition、status（pending/waiting_approval/running/succeeded/failed/cancelled）、attempts、input_redacted/output_redacted JSON、error_code/message、risk_level、approval_request、started_at/completed_at、duration_ms、worker_id |
| `agent_approvals` | 审批请求与绑定 | owner、agent_run、agent_step、tool_execution、tool_name、operation_summary、risk_level、reason、input_preview、input_json、input_hash、policy_version、status（pending/approved/rejected/expired/cancelled）、expires_at、decided_at/by、rejection_reason；CHECK status；索引 owner+status |
| `agent_events` | 有序、脱敏运行事件 | agent_run+sequence 唯一；event_type、step_id、payload_redacted JSON、created_at |
| `agent_jobs` | DB-backed 任务队列 | job_type、agent_run、payload JSON、status（queued/running/succeeded/failed/cancelled）、available_at、lease_owner、lease_expires_at、heartbeat_at、attempts、max_attempts、last_error、idempotency_key 条件唯一、timestamps；CHECK status；索引 status+available_at |
| `agent_triggers` | 有限主动执行触发器 | owner、name、goal、condition_type、condition_json、interval_seconds、enabled、last_triggered_at、next_run_at、last_run、timestamps |

## 2. 迁移操作与风险

- 全部为新建表/索引/约束，无删除/修改现有 M7 表，不影响既有数据；`makemigrations --check --dry-run` 无待生成迁移。
- 隔离验证命令（仅隔离库）：
  - `DATABASE_URL=<mindflow_m8_eval python manage.py migrate --noinput` → 全部应用成功；
  - `python manage.py migrate agent zero` → `agent.0001_initial` 回滚成功，`agent_runs` 表不存在；
  - `python manage.py migrate agent 0001` → 重新应用成功，`agent_runs`/`agent_jobs` 表恢复。
- 回滚影响：`migrate agent zero` 会删除 Agent 运行/计划/审批/事件/队列数据，真实环境回滚应使用备份恢复，不用于生产在线回滚。
- **开发库迁移状态**：M7.3 已存在 8 项 pending migrations；M8 新增 `agent.0001_initial` 后开发库应为 9 项 pending（未执行 migrate；需用户批准后按 M7.3 迁移文档备份、克隆库演练、迁移）。
- 事务/锁：Run 状态用 `select_for_update`；Job claim 用 `select_for_update(skip_locked=True)`；审批/Step 状态更新均在事务内；唯一约束防重复 Job/Plan/Step/Grant/审批相关的非法重复。
