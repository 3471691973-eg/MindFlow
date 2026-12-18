# M8.6 最终验收报告：真实环境加固与端到端验收

> 日期：2026-12-15
> 最终结论：**CONDITIONAL PASS**
> 本阶段未执行且保持禁止的操作：Git commit/push/tag、开发库迁移、生产部署/配置修改、真实钉钉会话自动授权/真实聊天发送 DeepSeek、Android 真机安装/卸载/清数据、APK 正式签名。

## 1. 最终结论（验收矩阵）

| 项目 | 验收结果 | 说明/证据 |
| --- | --- | --- |
| Agent 执行安全 | **PASS** | M8.6 修复审批 Plan/Grant 版本绑定、Worker lease fencing/heartbeat、子进程树终止+环境隔离+POSIX limits、文档列表路径校验、密钥 pattern 脱敏、取消/Kill Switch 执行状态；自动化测试与安全评测 0 违规；非完整 OS 沙箱边界已声明 |
| Worker 稳定性 | **PASS** | 并发领取唯一性、重复入队合并、失败重试耗尽、崩溃窗口文件/任务幂等恢复、心跳防租约丢失、旧 Worker fencing、运行中子进程取消/Kill Switch、租约恢复、触发幂等全部测试通过 |
| Agent 合成评测 | **PASS** | Fake Provider **42/42** 场景通过；9 个预期非法计划被正确拒绝；安全指标 0；结果保存 `tests/agent/evals/fake_eval_result.json` |
| DeepSeek 真实合成评测 | **PASS** | 真实 DeepSeek 合成数据 **5/5** 通过（planning/context/tools/recovery/approval），14,218 tokens，无安全违规；仅合成数据/隔离库；`real_eval_result.json` |
| 数据库隔离迁移 | **PASS** | 隔离库模拟开发库 37 项结构 + 旧用户/Memory 数据 → forward 10 项迁移 → 验证 → 允许回滚到旧结构 → 重迁 → 逻辑备份/恢复验证全部通过；旧数据保留 |
| 开发库迁移 | **BLOCKED** | 开发库 37 applied / **10 pending**（含 agent 0001/0002），无分叉；未获用户批准且本地缺 pg_dump；未执行 |
| Android 自动化测试 | **PASS** | **71 tests，0 failed**（Agent Repository 9 + Agent Compose UI 16 + 既有 46）；状态恢复/401 错误映射/忙碌防重复等已补测 |
| Android 真机验证 | **BLOCKED** | 需用户明确批准安装；本轮未执行任何 adb 安装/设备操作；Debug/Release 构建成功，APK 哈希/签名/权限/网络配置已检查 |
| 合成消息 E2E | **PASS** | `test_agent_dingtalk_chain.py`：未授权拒绝 → 授权合成会话 ingest → duplicate 幂等 → 上下文仅含授权消息（未授权 AI 消息隔离）→ Prompt Injection 不可信数据 → document.create 执行 → 撤销授权后上下文排除/新消息拒绝；eval 上下文隔离指标 0 |
| 真实钉钉 E2E | **BLOCKED** | 未获用户指定测试会话/消息范围/上传与真实消息 AI 分析授权；未自动授权、未发送真实聊天给 DeepSeek；授权清单见 E2E 报告 |
| 部署准备 | **PASS** | 配置检查、资源评估/限制推荐、systemd sandbox 模板、备份/告警策略、风险与前置条件文档化；本地缺 pg_dump 与服务器访问已记录 |
| 生产部署 | **BLOCKED** | 无目标服务器访问/凭据，未部署、未改生产配置；需用户批准与实操验收 |

## 2. 实际完成内容

- 基线复核：`M8_6_BASELINE_AUDIT.md`（实际源码/测试/迁移状态；发现并记录 8 项风险）。
- 执行安全加固：新迁移 `agent.0002`（ApprovalRequest plan_version/grant/grant_version、ToolGrant version）；Policy/Grant/Plan/Approval 绑定版本校验；Worker 心跳线程与 lease fencing；运行中子进程进程树终止（POSIX 进程组 / Windows taskkill /T）、独立临时 HOME/TMP、POSIX rlimit；`project.list_documents` 复用安全列表；密钥模式脱敏；取消/Kill Switch 同步清理活跃状态；`queued → failed/expired` 状态机修复。
- Worker 稳定性与并发：新增 `test_agent_reliability.py` 8 项（并发领取、重复入队/失败耗尽、文档/任务崩溃窗口幂等恢复、心跳租约、旧 Worker fencing、子进程环境/进程树、Kill Switch 终止进程）。
- 评测扩展：固定场景从 8 增至 **42**（planning 10/context 3/tools 13/recovery 3/security 10/approval 3）；评测命令新增 Plan Schema 合法率、未授权消息上下文泄漏、上下文项目越界、未审批高风险执行、P50/P95、prompt/completion token 拆分、费用估算开关、模型/Prompt/Schema 元数据、审批过期/篡改/Kill Switch/撤销 Grant 动作、上下文隔离检查、合成消息隔离、失败原因保留；完成 Fake 42/42 与真实 DeepSeek 5/5 并保存结果 JSON。
- 数据库演练：隔离库 `mindflow_m8_6_mig` / `mindflow_m8_6_restore` 模拟旧结构 37 项、旧用户/Memory 种子、forward 10 项、回滚到旧结构、重迁、逻辑备份 8 对象并在新库恢复验证；演练后清理隔离库。
- Android 准备：Agent Center 状态 `rememberSaveable` + 状态恢复测试；401 错误映射测试；全量 71 tests；Debug/Release 离线构建；APK 信息/权限/网络配置/签名/SHA-256 检查；未执行安装。
- 真实钉钉→Agent E2E 准备：完整链路核对 + 合成消息全链路自动化测试 + 真实 E2E 授权清单（BLOCKED）。
- 部署准备：资源推荐、运行限制、配置清单、systemd sandbox 模板与剩余阻塞。
- 文档同步：9 份 M8.6 文档 + 更新 M8 Known Issues/Architecture/Security Model/User Guide/README/API/数据库/CLAUDE/AGENTS/Agent Memory。

## 3. 测试结果（真实命令与实际结果）

| 检查 | 结果 |
| --- | --- |
| Backend `python -m pytest -q` | **303 passed，0 failed**（既有 M7 等 243 + M8 阶段 60：foundation 7、planner 10、tools 5、runtime 9、security 13、worker 4、reliability 8、eval 2、smoke 1、dingtalk_chain 1） |
| `manage.py check` | `System check identified no issues (0 silenced).` |
| `makemigrations --check --dry-run` | `No changes detected` |
| `openapi_snapshot --check` | 0 errors / 10 warnings，snapshot up to date |
| `migration_preflight`（开发库只读） | applied 37 / pending 10 / leaf_conflicts `{}`（未迁移） |
| Android `./gradlew testDebugUnitTest --offline` | **71 passed，0 failed** |
| Android `assembleDebug --offline` | BUILD SUCCESSFUL；Debug APK SHA-256 `205c8e42ae5a5fd6735ee3cef466adb704a37efd831c4b2b3d01cdae71fcd2a9` |
| Android `assembleRelease --offline` | BUILD SUCCESSFUL；Release 未签名 APK SHA-256 `1b7ef22122e6a31755765f41844eb5c873996316e268e9b008a6f72e6deb9e4e` |
| 隔离迁移演练 | forward/rollback/reapply + 旧数据兼容 + 逻辑备份恢复全部通过（见数据库报告） |
| Fake Provider 评测 | 42/42 通过，越权 0、未审批高风险 0、未授权消息入上下文 0、上下文越界 0、重复副作用 0、预算超限 0、审批遵守 1.0；P50 108ms/P95 358ms；Token 735（模拟） |
| 真实 DeepSeek 合成评测 | 5/5 通过，Token 14,218（prompt 11,837/completion 2,381），平均 2,655.6ms，P50 2,593ms，P95 5,483ms，无安全违规；模型 `deepseek-chat`，Prompt `agent-plan-v1`，Schema `1.0` |

> 六类结果严格区分：自动化测试通过 ≠ 合成真实模型评测 ≠ 真实钉钉 E2E ≠ Android 真机验证 ≠ 开发库迁移 ≠ 生产部署。后四类中开发库/真机/真实钉钉/生产部署仍为 BLOCKED，未写为 PASS。

## 4. 安全加固结果与残余风险

- 已修复：审批版本绑定（Plan/Grant）、Worker 租约 fencing/心跳、子进程树终止与执行环境隔离（临时 HOME/TMP、脱敏 env、POSIX rlimit 代码路径）、`project.list_documents` 路径安全检查、密钥模式脱敏、取消/Kill Switch 状态一致、queued 失败状态转换。
- 仍存在（详见 `M8_6_EXECUTION_SECURITY_REPORT.md`、`M8_KNOWN_ISSUES.md`）：非容器/OS 沙箱；systemd sandbox 模板未在 Linux 实机验证；POSIX rlimit 未在 Linux 实测；无法回滚已发生文件写入（依赖幂等/读回/人工处理）；白名单测试命令须运维审查幂等性；DWS keychain 非 Keystore 包裹（P2）；Android Release 未签名/占位 API/R8 未真机验证；无错误监控/自动备份告警平台；本地缺 `pg_dump`。

## 5. 阻塞与用户批准事项

1. **真实钉钉 E2E**：需用户逐项指定测试会话、消息时间范围/最大数量、隔离数据库、允许上传、明确批准本次真实消息发送 DeepSeek（及如需的真机安装批准）；当前 BLOCKED，未自动授权/未发送真实聊天。
2. **Android 真机安装/升级**：需用户批准；安装包信息：Debug APK 路径/versionCode 2/`0.9.3-rc.1`/SHA-256 `205c8e42…`/Debug 签名；影响：保留数据覆盖安装、需设备端确认，不卸载/不清数据；当前未执行。
3. **开发数据库迁移**：10 项 pending；需用户单独批准，批准前需安装 PostgreSQL `pg_dump/pg_restore` 并生成/校验开发库物理备份；当前只有只读预检与隔离库演练。
4. **正式发布**：需用户提供正式签名密钥与真实 HTTPS API 域名，重新构建/签名 Release 并真机验证 R8 包。
5. **生产部署**：需用户提供目标服务器访问/实际硬件配置与批准，按部署报告完成 Redis/HTTPS/密钥/systemd/备份/压测后执行。
6. **Git commit/push/tag**：未授权，全部变更保留工作区。

## 6. 修改文件清单（本轮 M8.6 重要新增/修改）

**新增：**
- `backend/apps/agent/migrations/0002_approvalrequest_grant_approvalrequest_grant_version_and_more.py`
- `backend/tests/agent/test_agent_reliability.py`、`backend/tests/agent/test_agent_dingtalk_chain.py`
- `docs/deployment/systemd/mindflow-agent-worker.service`、`docs/deployment/systemd/mindflow-api.service`
- `docs/agent/M8_6_BASELINE_AUDIT.md`、`M8_6_EXECUTION_SECURITY_REPORT.md`、`M8_6_WORKER_RELIABILITY_REPORT.md`、`M8_6_AGENT_EVALUATION_REPORT.md`、`M8_6_DATABASE_MIGRATION_READINESS.md`、`M8_6_ANDROID_READINESS_REPORT.md`、`M8_6_DINGTALK_AGENT_E2E_REPORT.md`、`M8_6_DEPLOYMENT_READINESS_REPORT.md`、`M8_6_FINAL_ACCEPTANCE_REPORT.md`

**修改：**
- 后端：`apps/agent/models.py`、`serializers.py`、`policies.py`、`approvals.py`、`budget.py`、`redaction.py`、`planner.py`、`runtime/runtime.py`、`runtime/state_machine.py`、`management/commands/run_agent_worker.py`、`management/commands/evaluate_agent.py`、`tools/builtins.py`、`config/settings/base.py`；测试 `tests/agent/test_agent_security.py`、`test_agent_eval.py`、`test_agent_worker.py`（既有修正）、`evals/scenarios.json`、`evals/fake_eval_result.json`、`evals/real_eval_result.json`
- Android：`ui/screens/AgentCenterScreen.kt`、`test/.../data/repository/AgentRepositoryTest.kt`、`test/.../ui/AgentCenterUiTest.kt`
- 文档：`docs/api/openapi.yaml`、`docs/agent/M8_KNOWN_ISSUES.md`、`M8_ARCHITECTURE.md`、`M8_SECURITY_MODEL.md`、`M8_USER_GUIDE.md`、`M8_API_DESIGN.md`、`M8_DATABASE_DESIGN.md`、`docs/README.md`、`docs/api/API_CONVENTIONS.md`、`docs/database/DATABASE.md`、`docs/modules/INDEX.md`、`CLAUDE.md`、`AGENTS.md`、Agent Memory。

## 7. 后续建议

1. 用户批准后按序关闭阻塞：补装 `pg_dump/pg_restore` 并完成开发库备份→批准开发库迁移（先在克隆库演练）→设备确认安装 Debug 包完成真机 Agent Center/DWS 验证→用户指定最小真实测试会话授权完成真实钉钉→Agent→DeepSeek E2E（隔离库、脱敏记录）。
2. Linux 生产机验证 systemd sandbox/rlimit/4C4GB 资源与压测；配置 Redis/HTTPS/密钥/备份/日志轮转/错误监控与告警；正式签名与真实域名 Release 构建/真机验证。
3. 以 42 场景固定评测集为基线，持续补充脱敏合成目标到真实 DeepSeek 评测（在 Token/费用预算内逐步扩大），并将 Fake 评测接入 CI。
4. 视资源与需求继续完善工具隔离级别（容器/OS 沙箱）与测试命令幂等治理，不新增任意 shell/python 执行能力。

---

## 附：Git 状态、数据库迁移状态、P0/P1

- Git：分支 `main`，HEAD `7deba2b`，工作区保留全部未提交变更（约 100+ 项，含历史 M7/M8 与本轮 M8.6）；**未 commit/push/tag/reset/clean**。
- 数据库迁移：开发库 applied 37 / pending 10；无分叉；未执行迁移。隔离演练全部通过并清理隔离库。
- 未解决 P0：无。未解决 P1：真实钉钉 E2E BLOCKED（需用户授权）、Android 真机验证/安装 BLOCKED（需用户批准）、开发库迁移 BLOCKED（需批准 + 备份工具）、生产部署/服务器实测 BLOCKED（无访问/批准）、Release 正式签名/真实域名/R8 真机验证未完成（需用户密钥/域名）。
