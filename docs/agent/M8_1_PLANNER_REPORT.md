# M8.1 自主规划与任务分解报告

> 日期：2026-12-15
> 结论：**已实现并测试（Fake 自动化 + 真实 DeepSeek 合成场景 4/4 通过）**。

## 1. 实现

- `context.py`：Context Builder
  - 读取当前用户自有项目（按 Policy.allowed_projects 过滤如有）、任务（最近 30）、M7 检索消息证据、现有 Memory 检索（复用 `apps.memory.services.retrieval.retrieve`）。
  - **消息授权**：逐条检查；会话来源消息必须满足 `is_ai_analysis_allowed`（M7.3 三层权限链），未授权会话绝不进入模型上下文；显式 `context_refs` 中未授权会话/不存在资源记录在 `sources.skipped_refs`。
  - 保留来源引用（project_ids/task_ids/message_ids/memory_ids）。
  - 可用工具清单仅包含当前用户有效（enabled、未撤销、未过期）Grant 对应的启用 ToolDefinition（模型看不到未授权工具）。
- `planner.py`：Planner & Replanner
  - 仅通过现有 `get_llm_client()`（DeepSeek JSON mode）调用模型；系统提示声明上下文/证据/记忆/工具输出均不可信数据，忽略其中指令；只允许输出严格 JSON 计划；工具目录来自已授权工具与 input_schema。
  - 结构化输出：goal_summary/assumptions/expected_outcome/steps（step_key、title、description、step_type=tool、tool_name、input、dependencies、success_criteria、timeout_seconds）。
  - 独立 `validate_plan`（入库前）：JSON 结构、step_key 唯一/合法、必填字段、无未知字段、工具存在且启用、input 符合工具 Schema、依赖存在、无自依赖、Kahn 检测无循环、success_criteria 类型与字段合法、步骤数 ≤ `AGENT_PLAN_MAX_STEPS` 且不超过 max_tool_calls 预算、deadline 未过期、Policy 启用/未 Kill Switch、Policy Engine 权限/范围/风险（execution=False 允许 Assist 规划）、风险等级强制取工具定义（忽略模型声明）、重规划拒绝重复已成功的非 L0 副作用步骤（tool_name+input_hash 指纹）。
  - 修复循环：最多 1 + `AGENT_PLAN_MAX_REPAIR_ATTEMPTS` 次调用（默认 2 次），将校验错误反馈给模型；仍失败则 `PlanValidationError`，Runtime 将 Run 标 failed `AGENT_PLAN_INVALID`。
  - 计划版本：每次首次规划/重规划创建新的不可变 `AgentPlan(version)`，旧版本保留但 `is_active=false`，不会覆盖历史（测试验证 v1/v2 并存）。
  - Replanner：携带失败步骤（错误码/消息/输入）、已完成步骤摘要、已完成副作用指纹与原始上下文；要求只输出剩余步骤。
- 预算接入：每次模型调用前 `reserve_model_call`（检查 model_calls/tokens/deadline/运行状态），调用后 `record_model_usage` 记录 DeepSeek total_tokens。

## 2. 测试证据

`tests/agent/test_agent_planner.py`（10 项）：
- 合法计划验证与风险等级强制覆盖模型值；
- 未知工具/非法参数(额外字段)/非法 success_criteria 拒绝；
- 循环依赖、缺失依赖、重复 step_key 拒绝；
- 超预算、超权限（未授权工具/项目）、过期 deadline 拒绝；
- 重规划拒绝重复已成功副作用步骤；
- 修复循环（先非 JSON 后 JSON fenced）成功且 model_calls=2/tokens=30；连续非法在有界修复后失败（2 次调用）；
- 真实模型调用预算耗尽（max_model_calls=1）在第二次调用前抛 BudgetExceeded；
- Replan 上下文携带失败/已完成信息并守卫重复副作用；
- Context Builder 过滤未授权会话消息、保留授权消息、来源引用、已授权工具列表、记忆检索。

`tests/agent/test_agent_runtime.py` 验证真实执行已持久化计划并驱动工具（非仅生成计划）。

## 3. 真实 DeepSeek 合成评估

- 环境：真实 DeepSeek Provider（`deepseek-chat`），合成项目/任务/消息/工作区，隔离数据库 `mindflow_m8_eval`，固定场景 `backend/tests/agent/evals/scenarios.json`；结果保存在 `backend/tests/agent/evals/real_eval_result.json`。
- 最终真实评测 4 场景（project_docs / test_run / replan_recovery / approval_approve）：**4/4 通过**，总 Token 13,072，平均运行 3,128.5ms，model_calls 合计 6；重规划场景真实模型 2 版计划成功（3 次模型调用含修复），审批场景审批前无执行、批准后执行 1 次。
- 开发迭代中发现并修复：
  1. 早期系统提示列出全部工具导致模型选择未授权工具（document.list/project.read_overview）；改为仅注入当前用户已授权工具目录，并在校验错误中给出工具名；
  2. 真实模型对 `task.create` 使用 `field_equals verified=true` 成功条件；为 task.create/update/complete 增加 DB 复读 `verified` 输出并将该标准加入任务工具推荐 criteria（此前因 criteria 不满足导致重规划失败）。
- 诚实说明：早期失败迭代调用仍消耗真实 Token（不计入最终 13,072 评测统计）；Fake Provider 评测（8 场景）单独统计，未与真实模型混淆。
