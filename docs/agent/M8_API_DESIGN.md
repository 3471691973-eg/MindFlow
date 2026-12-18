# M8 Agent API 设计

> 日期：2026-12-15
> 基础路径：`/api/v1/agent/`；认证：JWT Bearer（`IsAuthenticated`）；错误统一 `{"error":{"code","message","details","request_id"}}`；所有资源按 owner 过滤，跨用户 404；分页 `page/page_size/count/next/previous/results`（`StandardPagination`）。
> OpenAPI 快照已更新：`docs/api/openapi.yaml`（0 errors）。

## 1. Overview

`GET /api/v1/agent/overview` → 策略/Profile 摘要、活跃运行数、已完成数、待审批数、最近 5 条运行。
权限：仅当前用户。

## 2. Runs

| Method | Path | 说明 |
| --- | --- | --- |
| GET | `/agent/runs` | 列表；可选 `status`、分页；按创建时间倒序 |
| POST | `/agent/runs` | 创建运行；支持 `Idempotency-Key` 请求头或 body `idempotency_key`；同 key 返回 200 及原运行 |
| GET | `/agent/runs/{id}` | 运行详情 + active_plan + 当前计划 steps |
| POST | `/agent/runs/{id}/cancel` | 取消（终态返回 409；已取消幂等返回）；body `reason?` |
| POST | `/agent/runs/{id}/pause` | 暂停 queued/planning/ready/running/retrying；取消队列任务 |
| POST | `/agent/runs/{id}/resume` | 仅 paused 可恢复；重新入队；Kill Switch 开启返回 409 |
| POST | `/agent/runs/{id}/replan` | 请求新计划版本（ready/running/retrying/planning）；通过 job `mode=replan` 在 Worker 中调用 Replanner |
| GET | `/agent/runs/{id}/plan` | 返回 `{run_id, active, versions[]}`；可选 `version=` 查看历史版本 |
| GET | `/agent/runs/{id}/events` | 有序事件（`sequence` 递增）；可选 `after_sequence` 游标 + 分页 |
| GET | `/agent/runs/{id}/executions` | ToolExecution 列表（脱敏输入/输出、状态、attempts、duration） |

创建请求示例：

```json
{
  "goal": "整理当前项目进展并创建开发文档",
  "context_refs": [{"type": "project", "id": 3}, {"type": "conversation", "conversation_id": "cid-1"}],
  "autonomy_mode": "supervised",
  "deadline": null,
  "budget": {"max_tool_calls": 15, "max_model_calls": 8, "max_tokens": 20000, "max_execution_seconds": 600},
  "idempotency_key": "optional-key"
}
```

- `autonomy_mode`：`assist`（只规划，运行进入 ready 不执行工具）、`supervised`（默认：L0/L1 自动，L2/L3 审批，视风险策略）、`autonomous`（L0-L2 可按策略自动，L3 仍审批或按策略禁止）。
- `budget` 仅可收紧不可超过 Policy 上限（`min(requested, policy)`）；默认继承 Policy；包含内部 max_retries/max_replans 上限。
- 并发运行数受 AgentProfile.max_concurrent_runs 限制，超限返回 409。

## 3. Approvals

| Method | Path | 说明 |
| --- | --- | --- |
| GET | `/agent/approvals` | 列表；可选 `status`、`run_id`；调用时会过期已超时审批 |
| GET | `/agent/approvals/{id}` | 详情（含参数预览、input_hash、policy_version、过期时间） |
| POST | `/agent/approvals/{id}/approve` | 批准（body `note?`）；仅 pending 且未过期；再次校验当前 Policy/Grant；成功后 Step→pending、Run→running 并入队 Worker |
| POST | `/agent/approvals/{id}/reject` | 拒绝（body `reason?`）；Step failed APPROVAL_REJECTED、Run failed、剩余步骤取消；不执行工具 |

审批参数/策略版本变化后旧审批不再匹配，Worker 会要求新的审批；Kill Switch/授权撤销会取消待处理审批或阻止批准。

## 4. Tools / Grants

| Method | Path | 说明 |
| --- | --- | --- |
| GET | `/agent/tools` | 已注册工具列表（服务端同步内置 ToolDefinition；分页） |
| GET | `/agent/tools/{id}` | 工具详情（input/output Schema、风险、超时、是否需审批） |
| GET | `/agent/tool-grants` | 当前用户授权列表 |
| POST | `/agent/tool-grants` | 创建授权：`{tool_name|tool_definition_id, allowed_projects, allowed_workspaces, allowed_operations, max_risk_level, approval_mode, expires_at?, enabled?}`；同一工具已存在返回 409 |
| GET/PATCH | `/agent/tool-grants/{id}` | 查看/更新范围、风险上限、审批模式、启用状态（已撤销不能通过 PATCH 重新启用） |
| POST | `/agent/tool-grants/{id}/revoke` | 撤销（enabled=false、revoked_at；取消关联待审批/阻塞 waiting 步骤并结束对应活跃等待运行） |

- 未授权工具默认拒绝；`allowed_projects` 只允许当前用户拥有的项目；`allowed_workspaces` 必须匹配 `^[A-Za-z0-9_.-]{1,64}$`；`max_risk_level` L0-L3；`approval_mode` inherit/always/auto。
- `Tool Grant` 与 M7.3 消息授权完全独立，API 不修改 `collection_enabled/upload_enabled/ai_analysis_enabled`。

## 5. Policy / Kill Switch

| Method | Path | 说明 |
| --- | --- | --- |
| GET | `/agent/policy` | 当前用户策略 + Profile；首次访问自动创建默认策略（supervised/auto_low/L2） |
| PATCH | `/agent/policy` | 更新 enabled、autonomy_mode、default_risk_policy、max_risk_level、预算上限、重试/重规划上限、allowed_projects/workspaces、proactive_enabled、max_concurrent_runs/profile_enabled；成功后 version+1（使旧审批失效） |
| POST | `/agent/kill-switch` | body `{enabled, reason?}`；开启时 Kill Switch=true、version+1、取消所有活跃 Run/Step/Approval/Job；开启后新 Run/批准/工具执行均被拒绝 |

## 6. Triggers（有限主动执行）

| Method | Path | 说明 |
| --- | --- | --- |
| GET | `/agent/triggers` | 触发器列表 |
| POST | `/agent/triggers` | 创建：`{name, goal, condition_type: schedule|project_status_equals|task_status_exists, condition_json, interval_seconds, enabled}` |
| PATCH | `/agent/triggers/{id}` | 更新启用/条件/间隔/目标 |

触发检查由 `python manage.py run_agent_triggers --once` 执行；受 Policy `proactive_enabled`、Kill Switch、启用状态、最小间隔与幂等窗口限制，同一触发窗口不会重复创建 Run。

## 7. 错误码（新增）

`AGENT_DISABLED`、`AGENT_RUN_NOT_FOUND`、`AGENT_RUN_STATE_INVALID`、`AGENT_PLAN_NOT_FOUND`、`AGENT_PLAN_INVALID`、`AGENT_STEP_NOT_FOUND`、`AGENT_APPROVAL_NOT_FOUND`、`AGENT_APPROVAL_STATE_INVALID`、`AGENT_TOOL_NOT_FOUND`、`AGENT_TOOL_DENIED`、`AGENT_TOOL_INPUT_INVALID`、`AGENT_GRANT_NOT_FOUND`、`AGENT_GRANT_INVALID`、`AGENT_KILL_SWITCH`、`AGENT_BUDGET_EXCEEDED`、`AGENT_DEADLINE_EXCEEDED`、`AGENT_TRIGGER_NOT_FOUND`。

## 8. 安全与契约注意事项

- 模型输出永不直接执行；计划必须经 Tool 名称/Schema/依赖/权限/预算校验后才持久化。
- 请求体字段均经 DRF Serializer 验证；未知字段/非法枚举 400；跨用户访问 404。
- API 响应/事件/执行输出脱敏（敏感键名替换 `[REDACTED]`；输出大小限制；不记录密钥/聊天全文到日志）。
- 目前无 SSE/WebSocket；Android 使用轮询/手动刷新（`GET overview/runs/detail/plan/events/approvals`），避免引入不必要复杂度。
