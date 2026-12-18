# M8.6 Worker 稳定性与并发验证报告

> 日期：2026-12-15
> 结论：**PASS（自动化并发/崩溃窗口/租约/取消/恢复验证；多实例 Linux 压测未在目标服务器执行）**

## 1. 实现与修复

- `AgentJob` DB 队列保持：`enqueue_run_job`（同一 Run/类型活跃任务合并）、`claim_job`（事务 + `select_for_update(skip_locked=True)` + attempts + lease + heartbeat）、`heartbeat_job`（仅 lease owner 更新）、`finish_job`/`fail_job`（有 attempts 重排，否则 failed 并终止 Run）、`recover_expired_jobs`（租约过期重排/耗尽 failed）、`cancel_run_jobs`。
- M8.6 新增/加固：
  - Worker 心跳线程：`process_job` 在 `advance_run` 期间按 `min(lease/3, 10s)` 定时续租并更新 `heartbeat_at`/`lease_expires_at`，结束后关闭线程 DB 连接（避免连接泄漏）。
  - Lease fencing：`advance_run` 每轮前检查当前 Job 仍 RUNNING 且 lease_owner=worker_id 且租约未过期；`_record_step_result` 写回前再次检查；旧 Worker 失去租约后不再写入成功状态，由新租约 Worker 恢复（取消/暂停运行除外，允许记录终止状态）。
  - 取消/Kill Switch 同步标记活跃 Step/Approval/ToolExecution 为 CANCELLED，Subprocess 通过 `cancel_check` 轮询（0.2s）被进程树终止。
  - 步骤崩溃恢复：Worker 崩溃留下 RUNNING Step/ToolExecution 时，新 Worker 将 Step 置 pending、Execution 标记 `WORKER_LOST`（可重试），复用同一幂等键重执行；成功执行重放直接返回缓存结果。
  - 状态机允许 `queued → failed/expired`（Worker 在规划前多次失败/超时终止 Run 的场景此前会抛状态异常，已修复）。
  - 重复入队合并（同一 Run 活跃推进 Job 不重复创建）。

## 2. 稳定性场景测试结果

| 场景 | 测试 | 结果 |
| --- | --- | --- |
| 多 Worker 同时领取同一 Job | `test_concurrent_workers_claim_same_job_only_once`（真实两线程独立 DB 连接） | 仅 1 个 Worker 成功领取，attempts=1 |
| 同一 Run 重复入队 | `test_duplicate_enqueue_coalesces_and_worker_failure_exhaustion` | 返回同一 Job，不重复创建 |
| Worker 执行异常且重试次数耗尽 | 同上（mock `advance_run` 抛异常，max_attempts=1） | Job failed（last_error worker_error:RuntimeError），Run failed AGENT_WORKER_ERROR |
| 文档副作用后 Worker 崩溃 | `test_worker_crash_after_document_side_effect_recovers_idempotently` | 文件已写入但 DB 仍 RUNNING；恢复后 `document.create` 返回 idempotent=true/verified=true，同一 Execution attempts=2，文件无重复/内容正确，Run completed |
| 任务副作用后 Worker 崩溃 | `test_worker_crash_after_task_side_effect_recovers_without_duplicate_task` | Task 已创建 1 个；恢复后返回同一 Task id、idempotent=true，Task 数仍 1，Execution attempts=2，Run completed |
| 长任务期间心跳保持租约 | `test_worker_heartbeat_prevents_lease_loss_during_slow_tool`（lease=1s、命令 2.2s、线程执行） | 运行 1.1s 后其它 Worker `claim_job` 返回 None；Job 最终 succeeded，Run completed |
| 租约被抢占后的旧 Worker fencing | `test_stale_worker_fenced_after_lease_stolen` | 旧 Worker 不写成功结果（Run 仍 RUNNING/Execution RUNNING）；新 lease owner 恢复执行 attempts=2 并 completed |
| 运行中取消（含子进程） | `test_cancel_while_tool_process_running_terminates_it` / `test_kill_switch_terminates_running_subprocess_and_cancels_run` | 子进程被终止，未写完成标记文件，Execution/Run CANCELLED；Kill Switch 同效 |
| 租约过期回收/心跳 | `test_worker_job_claim_heartbeat_and_lease_recovery`（M8.0 测试） | 过期 Job 重新排队，attempts 递增并可再次领取 |
| 定时触发幂等 | `test_proactive_triggers_condition_frequency_and_idempotency` | 条件满足触发 1 次；同窗口/强制回拨不重复创建 Run；条件不满足跳过；Policy 关闭不触发 |
| 进程树与环境污染 | `test_subprocess_environment_sanitized_and_tree_killed` | 密钥环境变量不传入；HOME 为临时隔离目录；cwd 为授权工作区；取消后孙进程也被终止（未生成延迟标记文件） |

## 3. 外部副作用与崩溃窗口逐工具说明

> 核心问题：**工具已经完成真实副作用，但 DB 尚未记录成功时 Worker 崩溃会发生什么？**

| 工具类别/工具 | 幂等键/实现 | 结果回读 | 重复调用安全 | 崩溃窗口恢复 |
| --- | --- | --- | --- | --- |
| `document.create` / `workspace.create_file` | 执行级幂等键 + 内容相同返回 `idempotent=true` | 写后读回验证 `verified` | 相同内容安全；不同内容返回 `FILE_EXISTS` 不覆盖 | 复用幂等键重试；已测文件只存在一份/内容一致 |
| `document.update` / `workspace.update_file` | 执行级幂等键（同输入同一 Execution 行） | 写后读回验证 | 相同内容重复覆盖等价，安全 | 重试写入相同内容并读回，不产生额外文件；无部分写入中间态（先写完整内容） |
| `workspace.create_directory` | 已存在目录返回 created=false | 检查目标存在 | 幂等安全 | 重试返回 created=false，ok |
| `task.create` | 基于幂等键的确定性 UUIDv5 `client_request_id`（唯一约束） | DB 复读 `verified` | 重复调用返回同一 Task `idempotent=true` | 已测崩溃重试后 Task 仍 1 个且同 id |
| `task.update` / `task.complete` | 执行级幂等键；状态转换校验；done 幂等返回 | DB 复读 `verified` | 同输入覆盖/完成幂等安全 | 重试同状态/字段，不产生新对象 |
| `test.run_registered`（白名单固定命令） | 执行级幂等键（同一 Execution 行 attempts++） | 记录 exit_code/输出/耗时/截断 | 命令本身可能修改工作区文件（如测试写缓存/夹具）；白名单命令须由运维保证可重复执行；框架不改写命令语义 | 重试会再次运行该测试命令；不产生重复 DB 行；若测试命令有非幂等外部副作用需运维审查并避免 |
| `git.status/diff/log/branch_list`、project/task/document/workspace 只读、`test.list_registered`/`test.get_result` | 只读，无业务副作用 | — | 安全 | 重试无副作用 |
| 审批（L2/L3） | Approval 绑定参数/Plan/Grant/Policy 版本；执行级幂等键 | — | 同一审批不重复执行；参数变化需重新审批 | 审批通过后崩溃重试仍走同一幂等键，不会重复副作用 |
| 未注册的删除/git 写/网络/外部调用 | 不存在，无法被模型调用 | — | N/A | N/A |

**不确定结果说明**：若外部进程在写文件过程中崩溃（而非模型/DB 崩溃窗口），可能留下部分文件内容；当前工具采用“完整文本写入 + 读回验证”，读回不一致会返回 `WRITE_VERIFY_FAILED`（可重试）；无法自动回滚已写入的部分内容，需要重新执行覆盖（update）或人工处理。此风险已在 Known Issues 记录。

## 4. 未验证/限制

- 未在真实 Linux 多进程/多主机环境压测多 Worker；当前测试为 Windows 本机线程 + 独立 DB 连接模拟并发领取/租约/fencing。
- 心跳线程间隔与 lease 配置相关；若单次模型调用/工具耗时远超 lease 且心跳线程被阻塞（如极端 DB 不可用），仍可能触发租约回收，由 fencing 防止旧 Worker 写结果，由新 Worker 幂等恢复。
- 任务表/Step 状态与 Job 状态通过事务与幂等恢复保证最终一致；未引入外部事务消息中间件。
