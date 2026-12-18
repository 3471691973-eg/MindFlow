# M8 已知问题与限制

> 日期：2026-12-15

## P0 / P1

- 无已知 P0 级代码缺陷。
- **P1 / 外部阻塞（继承 M7.3，非 M8 回归）**：
  1. 真实钉钉 → Agent → DeepSeek 使用真实聊天的 E2E 未验证（未获用户指定测试会话及真实消息发送 DeepSeek 授权；M8 不自动授权、不扩大采集范围；M8 不把真实聊天发 DeepSeek）。真实 DeepSeek 评测仅使用合成项目/消息/工作区。
  2. Android 真机安装/升级未验证：M7.3 设备拒绝安装 `INSTALL_FAILED_ABORTED: User rejected permissions`；M8 未获得真机授权，不自动卸载/清数据/绕过；Android 验证为 JVM 单测 + Robolectric Compose UI 测试 + Debug/Release 构建。
  3. 开发数据库未迁移：M7.3 8 项 pending + M8 `agent.0001_initial`（预检为 9 项）；仅在隔离库验证 forward/rollback/re-migrate；需用户批准/备份后迁移。

## P2

1. **工具隔离级别**：当前为同机 Worker 进程 + 固定 argv 最小权限子进程（`shell=False`、cwd Allowlist、脱敏环境、超时/取消/输出截断/文件大小限制），**不是容器/OS 完整沙箱**；无 seccomp/namespace、无 CPU/内存 cgroup 硬限制；不应把它描述为完整安全沙箱。
2. **不可中断副作用**：文件/任务写入在系统调用中无法强制回滚；通过执行前/后检查、幂等键、读回验证、审批绑定、撤销取消等待步骤与审计降低重复/越权风险；极端并发下取消与副作用完成之间的状态按实际记录，不伪造回滚。
3. **Proactive 触发**：仅支持 `schedule`、`project_status_equals`、`task_status_exists` 三类有限条件，由 `run_agent_triggers --once` 命令/定时器驱动；无事件总线/实时推送，最小间隔与触发窗口幂等防护；需 Policy `proactive_enabled=true`。
4. **事件/更新**：Android 无 SSE/WebSocket，使用拉取/手动刷新；运行中状态需要用户点击刷新或重新进入页面。
5. **长期记忆**：完成时经验写入复用现有 Memory Service（只读/关闭/敏感/重复时静默跳过），没有独立的 Agent 记忆候选表；不写入工具日志/全量输出。
6. **工具覆盖**：25 个工具集中在 project/task/document/workspace/test(白名单)/git 只读；无删除、无 git commit/push、无外部消息/部署工具（按安全要求明确未注册）；L3 工具未提供。
7. **真实 DeepSeek 计划稳定性**：使用真实 DeepSeek 在合成场景 4/4 通过，但早期迭代因模型选择未授权工具/对 task.create 使用 verified 条件出现失败（已通过“仅提示已授权工具”和 task.create 读回 verified 改善）；不同真实目标下计划质量仍需评测集持续扩展；模型不可控输出始终经后端 Validator/Policy 拒绝。
8. **Android 依赖注入**：仓库实际使用手动 DI（`MindFlowApplication`），未引入 Hilt（任务书提到 Hilt 但现有项目未使用；M8 复用现状避免额外重构/破坏测试）。
9. **Release APK**：仍为未签名、API Base URL 占位 `https://api.mindflow.invalid/api/v1/`、R8 运行时未真机验证（继承 M7.3）；本轮未修改正式签名配置。
10. **DWS 凭据**：原生桥 keychain 位于 App 私有目录，未额外用 Keystore 包裹（继承 M7.3 P2）。
11. **OpenAPI warnings**：生成 0 errors / 10 warnings（9 个既有 enum 命名冲突 + 1 个新 Agent enum 命名冲突，均非错误）。
12. **环境**：`AGENT_WORKSPACE_ROOT` 默认目录 `backend/agent_workspaces/` 不会自动创建（无工作区时工具返回 WORKSPACE_NOT_FOUND）；部署需预先创建并设置权限；测试使用临时目录与 settings override。
13. **并发/多 Worker**：Job claim 使用 `SKIP LOCKED` + 租约；单 Run 由 `select_for_update` 串行推进；多 Worker 同时处理不同 Run 可并行；未做多实例 Worker 压测与高并发性能评测。


---

## M8.6 更新（2026-12-15）

- 已修复：审批绑定 Plan 版本/Grant 版本（`agent.0002` 新字段）、Worker 心跳与 lease fencing、子进程树终止/隔离 HOME/TMP/POSIX rlimit 代码路径、`project.list_documents` 路径校验、密钥 pattern 脱敏、取消/Kill Switch 执行状态、queued→failed/expired 状态转换。
- 开发库 pending migrations 更新为 **10 项**（新增 `agent.0002`）；隔离演练/回滚/重迁与逻辑备份恢复通过；开发库仍未迁移。
- 评测集扩展为 42 Fake 场景 + 5 真实 DeepSeek 合成场景；结果与指标见 `M8_6_AGENT_EVALUATION_REPORT.md`。
- 新增/残留风险：
  1. 仍非完整 OS/容器沙箱；POSIX rlimit 与 systemd sandbox 模板在 Windows 开发环境未实机验证（Linux 生产需实测）。
  2. 本地便携 PostgreSQL 无 `pg_dump/pg_restore`，迁移前必须安装客户端并验证物理备份恢复。
  3. 无法自动回滚已写入的部分文件内容（依赖读回验证/重试覆盖/人工处理）；白名单测试脚本的幂等性需运维审查。
  4. 真实钉钉 E2E、Android 真机安装/验证、开发库迁移、生产部署/服务器实测仍 BLOCKED/待用户批准；Release 仍未签名、API 占位、R8 未真机验证。
  5. 费用估算默认未配置单价（`estimated_cost_usd=0`, `pricing_configured=false`），需配置 `AI_INPUT_PRICE_PER_1M_USD`/`AI_OUTPUT_PRICE_PER_1M_USD`。
  6. OpenAPI 仍 0 errors / 10 warnings（enum 命名冲突）。
