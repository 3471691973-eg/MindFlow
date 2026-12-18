# M8.6 Agent 执行安全加固报告

> 日期：2026-12-15
> 结论：**PASS（自动化安全验证 + 最小权限加固；非完整 OS 沙箱，生产前置条件已列明）**

## 1. 本轮发现与修复

| 风险 | 修复内容 | 验证 |
| --- | --- | --- |
| 审批未绑定 Plan 版本与 Grant 版本 | `ApprovalRequest` 新增 `plan_version`、`grant` FK、`grant_version`；`ToolGrant` 新增 `version`（更新/撤销递增）；`request_approval` 记录当前 Plan/Grant 版本；`approval_is_valid` 与 `approve_request` 校验 Plan 版本、Grant 身份/版本；任一变化旧审批失效 | `test_approval_bound_to_plan_version_change_invalidates`、`test_approval_bound_to_grant_version_update_invalidates`、既有参数篡改/策略版本测试 |
| Worker 长任务租约过期可能被其它 Worker 重领并发执行 | Worker `process_job` 启动心跳线程按租约/3 间隔续租；`advance_run` 每步前与结果写回前校验当前 Job lease owner/有效期（fencing）；旧 Worker 失效后不再写结果，由新租约 Worker 恢复 | `test_worker_heartbeat_prevents_lease_loss_during_slow_tool`、`test_stale_worker_fenced_after_lease_stolen` |
| 子进程仅 terminate 直接子进程，孙进程可能存活；继承用户 HOME/TEMP | `run_process` POSIX `start_new_session=True` + 进程组终止；Windows `CREATE_NEW_PROCESS_GROUP` + `taskkill /T /F`（固定 argv，无 shell）终止进程树；每次执行创建独立临时目录作为 HOME/USERPROFILE/TMP/TEMP 并清理；POSIX 设置 `RLIMIT_CPU/FSIZE/AS/NOFILE` 软/硬上限（Windows 不适用） | `test_subprocess_environment_sanitized_and_tree_killed`、`test_cancel_while_tool_process_running_terminates_it`、`test_kill_switch_terminates_running_subprocess_and_cancels_run` |
| `project.list_documents` 直接 rglob，弱于安全列表 | 统一复用 `_list_files`（逐项符号链接/敏感路径/文档后缀校验） | `test_project_list_documents_skips_sensitive_and_symlink` |
| 工具输出存储可能包含凭据样式文本 | `redaction` 新增常见密钥 pattern 脱敏（`sk-`、`ghp_`、`AKIA`、`Bearer`），事件/ToolExecution/审批预览均脱敏 | `test_secret_patterns_redacted_in_events_and_storage` |
| 取消/Kill Switch 时运行中 `ToolExecution` 仍显示 RUNNING | `cancel_run`/`kill_switch` 同步将活跃 Step/Approval/Execution 置 CANCELLED，并允许已取消运行记录终止状态；子进程通过 `cancel_check` 每 0.2s 轮询被终止 | `test_kill_switch_terminates_running_subprocess_and_cancels_run`、取消测试 |
| L3 风险策略边界缺少显式验证 | 验证 L3 在 supervised/autonomous 下永不自动执行（需要审批），`deny_high` 直接拒绝；模型声明风险被忽略 | `test_l3_tool_requires_approval_or_denied_by_policy` |

## 2. 当前安全控制清单

- 工具名称白名单注册（25 个），模型不可创建/修改 ToolDefinition；未注册工具（shell/python 任意执行、文件删除、git write、部署、外部消息、L3 现无内置）一律拒绝。
- 默认拒绝：无有效 Grant 拒绝；Grant 支持用户、项目范围、工作区范围、operations、风险上限、审批模式、过期、撤销与版本。
- 每次执行重新读取最新 Policy/Grant/Plan/Approval；不信任客户端或模型；`shell=False`、固定 argv、白名单 command_id、cwd 限定工作区、输出截断、超时、取消。
- 路径：工作区名正则 + 根目录限制；拒绝绝对路径、`..`、`\`、NUL、`.git`/`.ssh`/`.aws`/`.android`、`.env*`、密钥/凭据后缀；逐级 symlink 检查 + resolve 复核；UTF-8 文件大小限制；写入前校验/写后读回；文档仅 .md/.markdown/.txt。
- 审批绑定：owner、AgentRun、AgentStep、Plan 版本、Tool 名、ToolExecution、参数 `input_json`/`input_hash`、Policy 版本、Grant 身份/版本、过期时间；批准时再次校验当前 Policy/Grant/Plan；拒绝后不可再批准绕过；过期由 API/Worker 标记。
- Kill Switch：Policy.kill_switch + version，取消所有活跃 Run/Step/Approval/Execution/Job；新 Run 409；批准/执行/审批检查拒绝；Trigger 执行查询过滤 kill_switch；运行中子进程被终止；关闭后可恢复（不删除历史）。
- 事件/执行输出/审批预览经 `redact`（敏感键名替换 + 密钥 pattern 脱敏 + 长度/输出限制），Worker/工具日志只记录 ID/工具名/错误类名/耗时。
- 预算/deadline：模型/工具调用前检查并计数，重试/重规划消耗预算与调用上限；`AGENT_BUDGET_EXCEEDED`/`AGENT_DEADLINE_EXCEEDED` 终止。

## 3. 仍存在的风险与边界（诚实声明）

1. **非完整 OS 沙箱**：当前为同机 Worker + 最小权限固定 argv 子进程；无容器/namespace/seccomp/AppArmor/cgroup 硬隔离。POSIX rlimit 在 Linux 上按代码路径生效但**本轮未在 Linux 实机验证**（开发机为 Windows 11；Windows 上不执行 rlimit/进程组路径，已验证 taskkill /T 与临时环境隔离）。
2. **Worker 与 API 同用户运行风险**：当前本地/默认以同一 OS 用户运行；生产必须使用独立 `mindflow-agent` 低权限用户 + `docs/deployment/systemd/mindflow-agent-worker.service` 中的 systemd sandbox 设置（NoNewPrivileges/PrivateTmp/ProtectSystem/ProtectHome/RestrictAddressFamilies/MemoryMax/CPUQuota 等），并限制工作区目录 ACL；这些 systemd 配置未在本轮执行验证。
3. **无法强制回滚已进入系统调用的副作用**：文件写入/任务创建在极短窗口不可中断；通过工具前/后校验、幂等键、DB 复读、审批绑定、取消与租约 fencing 降低影响；崩溃窗口测试证明文件/任务重复调用安全，但不能撤销已发生的文件修改或保证恶意白名单测试脚本无副作用（白名单测试应由运维审查脚本内容）。
4. **环境变量**：子进程仅保留 PATH/SYSTEMROOT/WINDIR/LANG/LC_ALL/PYTHONIOENCODING + 独立 HOME/TMP；PATH 仍可能包含系统命令（固定 argv 只调用 python/unittest 或 git），生产应最小化 Worker 环境变量（`EnvironmentFile` 不含密钥/无关凭据）。
5. **DWS/消息权限**：会话授权（采集/上传/AI）与 Agent Tool 授权仍完全独立；真实钉钉 E2E 需用户授权（未执行）；真实聊天从未发送 DeepSeek。
6. 继承 P2：DWS keychain 位于 App 私有目录未 Keystore 包裹；Android Release 未真机验证签名/域名/R8 运行时。

## 4. 生产部署必须满足的前置条件

- Linux 服务器使用独立低权限用户运行 Agent Worker；systemd unit 落实 `NoNewPrivileges`、`PrivateTmp`、`ProtectSystem=strict`、`ProtectHome=yes`、`ReadWritePaths` 仅包含授权工作区/必要运行目录、`RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX`、`MemoryMax`/`CPUQuota`/`TasksMax`；按需评估是否进一步使用容器（不在本轮引入 Docker 依赖）。
- 工作区根目录仅允许 Worker 读写，不包含 `.env`、密钥、生产代码；白名单测试命令由运维审查并固定配置。
- 运行环境变量仅提供必要配置；密钥只通过服务端 Secret/环境文件注入，禁止进入 APK/Git/日志。
- 定期审计 `agent_tool_executions`/`agent_approvals`/`agent_events` 与 Kill Switch/撤销事件；监控异常工具失败与超时。
