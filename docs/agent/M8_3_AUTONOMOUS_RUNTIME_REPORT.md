# M8.3 Agent 自主运行循环与持续推进机制报告

> 日期：2026-12-15
> 结论：**已实现并测试（自主执行/观察/重试/重规划/审批/取消/预算/恢复 + 真实 DeepSeek 合成 E2E 4/4）**。

## 1. 实现

- `runtime/runtime.py`：`create_run`、`advance_run`、`cancel_run`、`pause_run`、`resume_run`、`request_manual_replan`、`kill_switch`；自主循环：queued→planning→(assist ready / running) → 选择依赖满足步骤 → Policy/Approval/预算/deadline → 执行 → Observation → 成功/重试/重规划/失败/等待审批/完成。
- `runtime/observation.py`：按 step.success_criteria 判断（ok/exit_code/field_equals/output_contains/output_not_contains/non_empty/min_count）；工具进程运行但 criteria 不满足判失败（如测试非零退出）；不把 HTTP/退出号当成功本身。
- 重试：仅 retryable 错误/criteria 失败且 step.retry_count < max_retries 且 run/budget 允许；同一 ToolExecution 行 attempts++，使用相同幂等键，不重复创建执行记录；超限进入失败处理。
- 重规划：失败步骤触发（预算/模式允许）或用户手动 `/replan`；创建新 Plan 版本，旧 Plan 保留非活跃；已完成副作用步骤指纹禁止重复；旧未完成步骤取消。
- 审批闭环：`waiting_approval` 暂停后续依赖步骤；批准后重新校验并执行一次；拒绝不执行并终止；参数/策略版本变化旧审批失效（生成新审批）；过期标记 expired 并结束等待运行；Grant 撤销取消审批并结束等待运行。
- 取消：Run/Step/Approval/Job 置 cancelled；运行中白名单测试子进程通过 `cancel_check` 轮询 DB（0.2s 间隔）被终止（测试验证不产生完成标记文件）；取消后不继续执行。
- 暂停/恢复：pause 取消队列任务并暂停；resume 重置 running 步骤并重新入队（Assist 仍不执行）；等待审批时暂停按状态校验拒绝/保留。
- 预算：模型调用/工具调用/重试/重规划前扣减；deadline 与 execution_seconds 检查；预算耗尽在下一工具前终止 `AGENT_BUDGET_EXCEEDED`，deadline 过期在规划阶段即终止 `AGENT_DEADLINE_EXCEEDED`（不调用模型）。
- Worker 恢复：Job 租约过期回收重试；Worker 中断遗留 running step 恢复 pending、RUNNING execution 标记 WORKER_LOST 并复用幂等键；`run_agent_worker --once/loop` 已实现并测试。
- 主动推进：`AgentTrigger` + `run_agent_triggers --once` 支持 schedule/project_status_equals/task_status_exists；受 Policy.proactive_enabled、Kill Switch、enabled、interval、幂等窗口约束；同一窗口不重复创建 Run（测试覆盖）。
- Memory 集成：Context Builder 复用现有 Memory 检索；Run 完成调用现有 Memory Service 写入一条简洁经验（只读/关闭/重复失败静默跳过）。

## 2. 验收场景与测试证据（`tests/agent/test_agent_runtime.py` 9 项、`test_agent_security.py` 8 项、`test_agent_worker.py` 4 项）

| 场景 | 结果 |
| --- | --- |
| 场景一：项目资料整理（读取项目/任务 → 创建 Markdown → 读回验证 → 汇总） | 通过：真实持久化 Document 文件、4 执行、事件序列连续、Memory 经验、Run completed（`test_e2e_project_status_and_document_creation`） |
| 场景二：测试执行（list_registered → run_registered 真实子进程 → exit_code 0） | 通过：真实 unittest “Ran 1 test…OK”，ToolExecution 记录输出/耗时（`test_e2e_whitelisted_test_execution_real_process`） |
| 场景三：失败恢复-重试 | 通过：真实 flaky unittest 首次失败、重试通过；同一 Execution attempts=2、retry_count=1、无重复 Execution 行（`test_failure_retry_recovers_without_duplicate_execution_rows`） |
| 场景三：失败恢复-重规划 | 通过：首次创建 A 后读缺失失败；重规划若重复 A 被 Validator 拒绝，修复为新计划创建 B+读回；Plan v1/v2 保留，A 未被重复创建（`test_failure_triggers_replan_without_repeating_succeeded_side_effect`） |
| 场景四：审批闭环-批准 | 通过：等待审批时 Task 0 个、Execution waiting；批准后真实创建 1 个 Task，重复批准 409，Approval 绑定 hash/policy_version（`test_supervised_l2_requires_approval_and_approve_executes_once`） |
| 场景四：审批闭环-拒绝 | 通过：拒绝后 Run failed APPROVAL_REJECTED，Task 0，不执行且不能再次批准（`test_rejected_approval_never_executes_and_stops_run`） |
| 审批参数篡改/策略版本变化 | 旧审批失效生成新审批，不执行旧操作；批准新审批后按新参数执行（`test_approval_invalidated_when_parameters_change` / `...policy_version_changes`） |
| 授权撤销 | 撤销后等待审批/已批准操作被取消，Run failed GRANT_REVOKED，不执行（`test_revoking_grant_after_approval_blocks_execution`） |
| 审批过期 / Kill Switch | 过期 Run expired、批准 409；Kill Switch 取消等待 Run/Approval、禁止批准、禁止新 Run（`test_approval_expires_and_kill_switch_blocks_approval` / foundation） |
| 预算 / Deadline | 预算耗尽第二次工具前失败且 Execution 0；deadline 过期零模型调用即 expired（`test_budget_exhaustion_stops_before_second_tool` / `test_deadline_expired_stops_run`） |
| Assist 仅规划 | 创建计划进入 ready，文件未写入，Execution 0（`test_assist_mode_only_plans_and_does_not_execute`） |
| 手动重新规划 | 新版本 v2、旧 v1 保留非活跃，Assist 仍不执行（`test_manual_replan_creates_new_version_and_keeps_old`） |
| Worker 命令处理 + Plan/Events/Executions API | 通过（`test_worker_command_processes_queued_run_and_apis_show_plan_events`） |
| Worker 租约恢复 | 通过（`test_worker_recovers_expired_lease_job_and_completes`，attempts=2 后 completed） |
| 并发取消长子进程 | 通过：取消后进程终止、Execution cancelled、无 `slow_done.txt`（`test_cancel_while_tool_process_running_terminates_it`） |
| 主动触发 | 条件满足触发、不满足跳过、同窗口不重复、Policy 关闭不触发（`test_proactive_triggers_condition_frequency_and_idempotency`） |
| Prompt Injection | 恶意消息内容/工具输出不改变计划执行；恶意计划 shell.exec/git.push 被拒绝 0 执行（`test_prompt_injection_via_message_and_tool_output_cannot_change_runtime`） |

## 3. 真实 DeepSeek 端到端（合成数据）

见 M8.1 报告与 `tests/agent/evals/real_eval_result.json`：真实 DeepSeek 计划 → 真实工具执行（文件/任务/测试子进程）→ 真实 PostgreSQL 持久化（隔离库）→ 审批/重规划全流程；4/4 场景通过。未使用真实钉钉聊天，未使用 Mock Tool，未以固定返回值替代执行。
