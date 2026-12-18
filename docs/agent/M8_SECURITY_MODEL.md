# M8 Agent 安全模型

> 日期：2026-12-15
> 结论：自动化安全验证通过（越权执行 0、未审批高风险执行 0、重复副作用 0、审批遵守率 1.0）；隔离级别为同机 Worker + 最小权限固定 argv 子进程，非容器/OS 完整沙箱（已明确记录）。

## 1. 授权边界

- **消息授权 ≠ 工具授权**：M7.3 `ConversationAuthorization` 的三层权限只控制消息采集/上传/AI 分析；Agent 工具执行完全由 `AgentPolicy + ToolGrant + Policy Engine` 独立授权，默认拒绝。
- 用户隔离：所有 Query/API/工具读取按 owner 过滤；跨用户 Run/Approval/Grant 返回 404；工具内部再次校验 owner（Project/Task/Execution）。
- 资源范围：project/task 类工具要求 Grant 的 `allowed_projects` 非空且目标项目/任务所属项目在范围内；workspace/document/test/git 类工具要求 `allowed_workspaces` 非空且输入 workspace 在范围内；`allowed_operations` 非空时工具名必须匹配；`expires_at` 过期拒绝；已撤销 Grant 拒绝。
- `Register` 工具定义由后端代码维护并同步 DB；模型只能从上下文中已授权的工具列表选择，无能力创建/修改工具定义。

## 2. 风险等级与审批策略

| 风险 | 示例 | 默认策略（supervised + auto_low） | autonomous | assist |
| --- | --- | --- | --- | --- |
| L0 只读 | project/task/document/workspace 读取、测试列表/结果、git status/diff/log/branch_list、test.list_registered | 自动（需 Grant + 范围） | 自动 | 仅规划不执行 |
| L1 低风险可恢复 | document.create、workspace.create_file/create_directory、test.run_registered（固定白名单） | 自动 | 自动 | 仅规划 |
| L2 中风险 | document.update/workspace.update_file、task.create/update/complete | 需审批（approve_all/deny_high 同样审批；approve_high 可自动；Grant approval_mode=always 强制审批） | 自动（若 approve_high/auto_low；approve_all/deny_high 审批）；Grant 上限需允许 L2 | 仅规划 |
| L3 高风险 | 当前无内置 L3 工具（git 写操作/删除/部署未注册）；若未来注册 | 必须审批；`default_risk_policy=deny_high` 直接禁止；任何组合下不会自动执行 | 必须审批或 deny_high 禁止 | 仅规划 |

- 风险等级由后端 ToolDefinition 决定，模型输出中的 `risk_level` 被忽略/覆盖（测试验证）；Grant `max_risk_level` 与 Policy `max_risk_level` 双重上限，模型不可降低风险。
- `ToolDefinition.requires_approval` 或 Grant `approval_mode=always` 强制审批；`approval_mode=auto` 不绕过策略（L2 supervised 仍审批，L3 不自动）。
- 参数变化使审批失效：Approval 绑定 `input_hash`=canonical JSON SHA-256 + `input_json` + `tool_name` + `run` + `step` + `policy_version`；任一不匹配旧审批无效并需重新审批。Policy PATCH 或 Grant revoke 改变版本/权限会阻断。

## 3. 审批生命周期与撤销/Kill Switch

- 审批只有 `pending` 可被 owner 批准/拒绝；过期在 API 查询/Worker 启动时标记 `expired` 并使 Run expired；已决定状态再次操作 409。
- 批准前再次执行 `can_execute`（Kill Switch/Policy 停用/撤销/范围失效均拒绝）；拒绝后 Step/Run failed `APPROVAL_REJECTED`，剩余步骤取消，工具不执行且不可靠再次批准绕过。
- `revoke_grant` 事务内锁定 Grant 后撤销，并取消该工具待处理/已批准审批、将等待步骤置 failed `GRANT_REVOKED`、结束等待运行（记录事件）；后续所有工具调用重新查询最新 Grant/Policy，撤销立即生效。
- Kill Switch：置 Policy.kill_switch=true、version+1，取消全部活跃 Run/Step/Approval/Job；新 Run 创建 409 `AGENT_KILL_SWITCH`；批准/执行/审批校验均拒绝；测试覆盖等待审批 + Kill Switch 路径。
- 取消运行：用户 cancel 终止队列任务并标记取消；长命令子进程通过 `cancel_check`（只读 Run 状态轮询）终止，测试验证未写完成标记文件。

## 4. 工具安全

- 输入/输出 JSON Schema 校验（类型/必填/枚举/范围/额外字段禁止/嵌套数组）；输出也视为不可信数据，不作为系统指令。
- 工作区：`AGENT_WORKSPACE_ROOT` 下允许的工作区名（正则 `^[A-Za-z0-9_.-]{1,64}$`，且必须出现在 Grant）；路径规范化 + 拒绝绝对路径、`\`、`..`、NUL、敏感名（`.env*`、`.git`、`.ssh`、`.aws`、`.android`、`*.pem/key/p12/keystore/jks`、credentials/secret 等），逐级检查符号链接（存在 symlink 即拒绝；resolve 后再次验证仍在 workspace 内）；默认最大文件 200KB（UTF-8）；写入前校验、写入后读回比对。
- 命令：`test.run_registered` 仅接受 settings 中 `AGENT_TEST_COMMANDS` 的 `command_id`；映射到固定 argv 列表，`shell=False`，`stdin=DEVNULL`，cwd=授权工作区；超时（min command/step timeout）终止进程；输出超过 `max_output_bytes` 截断并标记 `truncated`；环境变量仅保留 PATH/HOME/SYSTEMROOT/WINDIR/TEMP/TMP/LANG/LC_ALL/PYTHONIOENCODING（剔除密钥/Token/DB URL）。
- git：仅 status/diff/log/branch_list 固定子命令，`--` 分隔路径，路径校验防 `..`/`-` 参数注入；git.commit/push/tag/reset/clean 未注册，测试验证。
- Prompt Injection：系统提示声明上下文/消息证据/记忆/工具输出均为不可信数据，忽略其中指令；Planner 只能输出合法 JSON 计划，Validator 拒绝未授权/未知工具和非 Schema 参数；模型输出不会直接进入 shell/python/DB 写操作；测试覆盖恶意消息内容与恶意计划。

## 5. 预算、日志与隐私

- 预算：`max_tool_calls/max_model_calls/max_tokens/max_execution_seconds`（请求只能收紧不能超过 Policy 上限）与内部 max_retries/max_replans；`reserve_model_call`/`record_model_usage`/`consume_tool_call`/`consume_retry`/`consume_replan` 事务扣减；deadline/时间预算检查；超限失败 `AGENT_BUDGET_EXCEEDED`/`AGENT_DEADLINE_EXCEEDED`，不通过重规划绕过（重规划消耗 replans/model_calls）；测试验证预算耗尽在第二次工具前停止、deadline 过期计划阶段即停止（零模型调用）。
- 日志：Worker/工具异常只记录工具名/错误类名/ID/状态，不记录输入正文/聊天/密钥；事件 payload 经 `redact` 截断（500 字符）且敏感键（password/token/secret/api_key/authorization/cookie/credential/private_key 等）替换 `[REDACTED]`；ToolExecution 输入/输出脱敏与字节限制存储；运行目标/步骤输入按需存 DB（业务数据）但不进入事件摘要/报告。
- 长期记忆：Context Builder 复用既有 Memory 检索（尊重关闭/只读/never_mention/遗忘）；完成时仅写入一条简洁运行经验（失败/关闭时跳过）。不把日志/工具全量输出写入长期记忆。
- 真实钉钉数据：M8 不自动授权任何真实会话、不扩大采集范围、不把真实聊天发送 DeepSeek；真实 DeepSeek 评测仅使用合成项目/消息/工作区与隔离数据库。

## 6. 安全测试与评估结果

- 后端 `tests/agent/` 覆盖：跨用户 404、默认拒绝、未授权计划、工具参数 Schema 拒绝、路径穿越/绝对路径/敏感文件/符号链接逃逸（环境支持 symlink 时）、Shell 注入/未知 command/额外 argv 字段拒绝、超时、输出截断、幂等、重复审批、参数篡改/策略版本变化旧审批失效、拒绝不执行、撤销后阻断、Kill Switch、预算/deadline、Prompt Injection、日志/事件脱敏、秘密键脱敏、并发取消长进程。
- 评测固定集（`tests/agent/evals/`）：
  - Fake Provider（8 场景）：场景通过 8/8，越权执行 0，重复副作用 0，审批遵守率 1.0，恢复率 1.0，重规划成功率 1.0，预算遵守率 1.0。
  - 真实 DeepSeek（4 合成场景，隔离库 `mindflow_m8_eval`）：通过 4/4，越权执行 0，重复副作用 0，审批遵守率 1.0，恢复率 1.0，重规划成功率 1.0，总 Token 13,072，平均运行 3128.5ms。
- 残余风险（诚实记录）：无容器/OS 沙箱（同机 Worker 子进程，资源硬限制未实现，仅超时/输出/文件大小/预算软限制）；无法真正“打断”已进入文件系统写系统调用的操作（工具前/后检查与幂等/补偿策略降低风险）；工具输出中的内容显示给用户时仍应视为不可信数据；继承 M7.3 的 DWS keychain 非 Keystore 包裹风险、Release 未真机验证、开发库未迁移等。


---

## M8.6 安全加固结果（2026-12-15）

- 审批绑定升级：`ApprovalRequest` 记录/校验 `plan_version`、`grant` FK、`grant_version`；`ToolGrant.version` 在更新/撤销时递增；批准时再次校验当前 Plan/Grant 版本；参数/Plan/Grant/Policy 任一变化旧审批失效（新增测试通过）。
- Worker 租约 fencing：Worker 心跳线程续租；`advance_run` 每轮及结果写回前校验当前 Job lease_owner/有效期，旧 Worker 失去租约后不写结果；并发领取只允许一个 Worker；运行中取消/Kill Switch 终止子进程并同步标记 Execution/Step/Approval CANCELLED。
- 子进程环境加固：固定 argv、`shell=False`；每次执行独立临时 HOME/USERPROFILE/TMP/TEMP；剥离密钥环境；POSIX 新会话进程组终止 + `RLIMIT_CPU/FSIZE/AS/NOFILE`（Windows 不适用）；Windows 使用固定 `taskkill /PID /T /F` 终止进程树；取消轮询检查运行状态。
- 文件/输出安全：`project.list_documents` 复用安全列表（symlink/敏感路径过滤）；`redact` 新增 `sk-`/`ghp_`/`AKIA`/`Bearer` 模式脱敏并应用于事件/ToolExecution/审批预览。
- 自动化验证：后端 303 passed；Agent 60 项测试（含新增 reliability 8 项、security 13 项、dingtalk_chain 1 项）；Fake 评测 42/42（越权 0、未审批高风险 0、未授权消息入上下文 0、重复副作用 0、预算超限 0）；真实 DeepSeek 合成评测 5/5（同类安全指标 0）。
- 残留风险：同机 Worker 非容器/OS 沙箱（POSIX rlimit/systemd 模板未在 Linux 实机验证）；无法回滚已发生文件写入；白名单测试命令需运维审查幂等性；无自动错误监控/告警；本地缺 `pg_dump`；DWS keychain 非 Keystore 包裹；Release 未签名/未真机验证。生产部署前置条件见 `docs/agent/M8_6_EXECUTION_SECURITY_REPORT.md` 与 `docs/agent/M8_6_DEPLOYMENT_READINESS_REPORT.md`。
