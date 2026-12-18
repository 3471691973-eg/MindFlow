# MindFlow M8 最终验收报告：高自主个人 Agent 系统（M8.0–M8.5）

> 日期：2026-12-15
> 最终结论：**CONDITIONAL PASS**
> 范围：Django `apps.agent` 控制面/Runtime/Tool Registry/Worker + Android Agent Center + 固定评测集 + 文档/Agent Memory
> 未执行：Git commit/push/tag、开发库迁移、生产部署、真实钉钉会话授权、真实聊天发送 DeepSeek、真机安装/卸载/清数据。

---

## 1. M8 最终架构

```text
Android Agent Center (Compose + AgentRepository + ViewModel + Retrofit AgentApi)
        │ 认证 JWT / 用户隔离 / 审批 / 授权 / 策略 / Kill Switch
Django /api/v1/agent/*（Control Plane API）
        │
Agent Runtime (apps/agent)
  ├── Context Builder（项目/任务/M7.3 授权消息证据/既有 Memory；逐条 AI 权限过滤；来源引用）
  ├── Planner / Replanner（已有 DeepSeek Provider JSON mode；仅显示已授权工具；结构化计划）
  ├── Plan Validator（Schema/工具/参数/依赖无环/权限/预算/deadline/副作用去重）
  ├── Policy Engine（默认拒绝；Policy+Grant+范围+风险+自主模式+审批绑定）
  ├── Approval Service（input_hash/policy_version/过期绑定；批准/拒绝/撤销/过期）
  ├── Tool Registry/Executor（25 个内置工具；固定 argv 子进程；路径/命令安全；超时/取消/截断）
  ├── Observation Evaluator（success_criteria，不只退出码/200）
  ├── Budget Manager（tool/model/token/时间/重试/重规划/deadline）
  └── DB Queue Worker（AgentJob SKIP LOCKED + lease/heartbeat + 恢复；management command）
        │
PostgreSQL（12 张 agent_* 表）+ 授权工作区文件系统 + 白名单命令 + git 只读 + 既有 Memory Service
```

详见 `M8_ARCHITECTURE.md`、`M8_API_DESIGN.md`、`M8_SECURITY_MODEL.md`。

## 2. 实际完成的功能

- M8.0：Agent 数据模型/迁移、Run/Step 状态机、Policy/Grant 权限底座、审批与事件基础、DB-backed Job 队列/租约/心跳/恢复、Worker 命令、Kill Switch、暂停/恢复/取消、用户隔离、幂等创建、API 基础。
- M8.1：Context Builder（授权过滤/来源引用/记忆检索/已授权工具）、结构化 Planner + 独立 Validator + 有界修复、不可变 Plan 版本、Replanner、预算接入、真实 DeepSeek 合成评测。
- M8.2：25 个注册工具（project/task/document/workspace/test/git 只读）、Policy Engine 完整校验、审批绑定、路径/符号链接/敏感文件保护、命令白名单固定 argv/脱敏环境/超时/取消/输出截断、幂等与读回验证、Git 写操作未注册、Grants/Tools API。
- M8.3：自主执行循环、Observation criteria、重试、重规划、审批闭环（批准/拒绝/过期/失效/撤销/Kill Switch）、并发取消长测试进程、预算/deadline 终止、Worker 崩溃恢复、有限 Proactive Triggers、Memory 检索与完成经验写入。
- M8.4：Android Agent Center 七个标签（首页/新目标/Plan Viewer/Run 详情/Approval Center/Tool Permissions/Agent Settings + Kill Switch）、AgentRepository、ViewModel/导航集成、状态/错误/空/加载/重试/重复提交保护、8 Repository + 15 Compose UI 测试。
- M8.5：固定评测集（Fake 8 场景 + 真实 DeepSeek 4 场景）、真实 DeepSeek 合成端到端（真实工具执行 + 真实持久化）、全量回归、隔离迁移验证、OpenAPI 更新、完整文档与 Agent Memory。

## 3. 新增/修改代码模块

**新增后端：**
- `backend/apps/agent/models.py`、`migrations/0001_initial.py`、`serializers.py`、`schema.py`、`redaction.py`、`events.py`
- `policies.py`、`approvals.py`、`budget.py`、`context.py`、`planner.py`
- `tools/{registry,workspace,builtins,executor,errors}.py`
- `runtime/{state_machine,jobs,observation,runtime}.py` + `runtime/__init__.py`
- `api/{views,urls,__init__}.py`
- `management/commands/{run_agent_worker,run_agent_triggers,evaluate_agent}.py`
- `backend/tests/agent/{conftest,test_agent_foundation,test_agent_planner,test_agent_tools,test_agent_runtime,test_agent_security,test_agent_worker,test_agent_eval,test_agent_smoke}.py` + `tests/agent/evals/{scenarios.json,fake_eval_result.json,real_eval_result.json}`
- `backend/config/urls.py`、`config/settings/base.py`（INSTALLED_APPS、AGENT_* 配置）、`apps/common/error_codes.py`

**新增 Android：**
- `data/repository/AgentRepository.kt`、`ui/screens/AgentCenterScreen.kt`
- `test/.../data/repository/AgentRepositoryTest.kt`、`test/.../ui/AgentCenterUiTest.kt`
- 修改：`data/remote/dto/ApiDtos.kt`、`data/remote/MindFlowApi.kt`、`MindFlowApplication.kt`、`ui/MindFlowViewModel.kt`、`ui/MindFlowApp.kt`

**文档：** `docs/agent/` 全部 14 份文档；更新 `docs/README.md`、`docs/api/API_CONVENTIONS.md`、`docs/api/openapi.yaml`、`docs/database/DATABASE.md`、`docs/architecture/OVERVIEW.md`、`docs/modules/INDEX.md`、`CLAUDE.md`、`AGENTS.md`、Agent Memory。

未修改 M7.3 已稳定的消息采集/会话授权/记忆核心逻辑（仅复用与读取）。

## 4. 数据库模型和迁移说明

- 新表 12 张：agent_profiles、agent_policies、agent_tool_definitions、agent_tool_grants、agent_runs、agent_plans、agent_steps、agent_tool_executions、agent_approvals、agent_events、agent_jobs、agent_triggers（详见 `M8_DATABASE_DESIGN.md`）。
- 迁移：`agent.0001_initial`（新建表/索引/约束，无破坏性操作；`makemigrations --check --dry-run` 无变更）。
- 隔离库 `mindflow_m8_eval` 验证：fresh migrate 成功；`migrate agent zero` 回滚成功（`agent_runs` 为 NULL/表移除）；`migrate agent 0001` 重迁成功（agent_runs/agent_jobs 恢复）。
- **开发库未迁移**：只读 `migration_preflight` 显示已应用 37、待迁移 **9**（`agent.0001_initial` + M7.3 的 8 项），无迁移分叉；需用户批准后按备份/演练流程执行。

## 5. API 接口清单

- `GET /api/v1/agent/overview`
- `GET/POST /api/v1/agent/runs`；`GET /runs/{id}`；`POST /runs/{id}/cancel|pause|resume|replan`；`GET /runs/{id}/plan|events|executions`
- `GET /approvals`、`GET /approvals/{id}`、`POST /approvals/{id}/approve|reject`
- `GET /tools`、`GET /tools/{id}`；`GET/POST /tool-grants`、`GET/PATCH /tool-grants/{id}`、`POST /tool-grants/{id}/revoke`
- `GET/PATCH /policy`、`POST /kill-switch`
- `GET/POST /triggers`、`PATCH /triggers/{id}`
（详见 `M8_API_DESIGN.md`；OpenAPI 快照已生成，0 errors / 10 warnings，检查 up to date。）

## 6. Tool Registry 工具清单（25）

- Project：`project.list`、`project.get`、`project.read_overview`、`project.list_documents`（L0）
- Task：`task.list`、`task.get`（L0）；`task.create`、`task.update`、`task.complete`（L2，Supervised 需审批；DB 复读 verified；create 确定性幂等）
- Document：`document.read`、`document.list`（L0）；`document.create`（L1）；`document.update`（L2）
- Workspace：`workspace.list_files`、`workspace.read_file`（L0）；`workspace.create_file`、`workspace.create_directory`（L1）；`workspace.update_file`（L2）
- Test：`test.list_registered`、`test.get_result`（L0）；`test.run_registered`（L1，仅固定白名单 argv，无 shell）
- Git 只读：`git.status`、`git.diff`、`git.log`、`git.branch_list`（L0）
- **未注册/禁止**：git.commit/push/tag/reset/clean、任意 shell/python 执行、删除、部署、外部消息发送、权限/凭据修改。
- 逐项输入/输出/范围/验证见 `M8_TOOL_CATALOG.md`。

## 7. Agent Policy 和权限模型

- 默认拒绝未授权工具；Grant 必须启用/未撤销/未过期；`allowed_operations`（如配置）限制工具名；项目/任务工具要求 `allowed_projects` 非空且资源匹配；workspace/document/test/git 要求 `allowed_workspaces` 非空且输入 workspace 匹配。
- Policy：autonomy_mode（assist/supervised/autonomous）、default_risk_policy（approve_all/auto_low/approve_high/deny_high）、max_risk_level、预算/重试/重规划上限、allowed_projects/workspaces、proactive_enabled、kill_switch、version。
- 风险由后端 ToolDefinition 固定，模型声明被忽略；Grant/Policy 风险上限双重校验；L3 永不会自动执行（必须审批或 deny_high 禁止）；Assist 只规划不执行。
- 审批绑定 owner/run/step/tool/input_json/input_hash/policy_version/expires_at；参数或策略版本变化旧审批失效；批准时再校验 Policy/Grant；撤销/Kill Switch 立即阻断并取消等待审批/运行。
- 消息授权（M7.3 采集/上传/AI）与工具执行授权完全分离；Context Builder 消息证据逐条要求 `is_ai_analysis_allowed`。

## 8. Agent Runtime 状态机

- Run：queued → planning → ready/running/failed/cancelled/paused/expired；running ↔ waiting_approval/retrying/paused/planning；waiting_approval → running/failed/cancelled/expired；retrying → running/failed/cancelled/paused/planning；终态 completed/failed/cancelled/expired 不可再迁移（`paused` 为支持暂停/恢复的 M8 扩展）。
- Step：pending → running/waiting_approval/skipped/cancelled/failed；running → succeeded/failed/pending/waiting_approval/cancelled；waiting_approval → pending/running/failed/cancelled；failed → pending（重试）/cancelled；succeeded/skipped/cancelled 终态。
- 非法状态转换抛 `AGENT_RUN_STATE_INVALID`（409）；数据库事务 + 行锁保护。

## 9. Worker 执行机制

- `AgentJob` DB 队列：`enqueue_run_job`（避免同 run 重复活跃任务）、`claim_job`（`select_for_update(skip_locked=True)` + attempts + 租约 + 心跳）、`heartbeat_job`、`finish_job`、`fail_job`（有次数重排，否则失败）、`recover_expired_jobs`（租约过期回收）、`cancel_run_jobs`。
- Worker：`python manage.py run_agent_worker --once --limit N` / `--loop --sleep S`；默认租约 120s；失败重试至 max_attempts；步骤/执行幂等键与恢复逻辑防重复副作用。
- 测试验证：命令领取执行完成、租约过期后 attempts=2 恢复完成、Worker 崩溃遗留 running step 恢复 pending/Execution WORKER_LOST、并发取消终止真实子进程。
- Proactive：`run_agent_triggers --once` 检查启用且 Policy proactive_enabled 的 Trigger，受 Kill Switch、最小间隔、幂等窗口约束。

## 10. Android 页面和交互

- 路由/抽屉新增 **Agent Center**（`agent`）；既有页面不变。
- 标签页：首页（状态/模式/Kill Switch/进行中/等待审批/已完成/最近运行/失败阻塞/刷新/创建目标/审批入口）、新目标（目标/模式/关联项目/预算/校验/忙碌禁用）、Plan Viewer（版本切换/摘要/假设/步骤工具风险状态依赖/参数/错误）、Run 详情（状态/预算/错误/结果/步骤/事件/暂停/恢复/重新规划/取消及原因）、Approval Center（操作摘要/工具/风险/原因/参数摘要/策略版本/过期/批准/拒绝及原因/忙碌防重复）、Tool Permissions（工具列表/默认拒绝/授权项目与工作区解析/风险上限/审批模式/禁用启用/更新范围/撤销）、Agent Settings（策略字段/保存/Kill Switch 开启关闭）。
- 状态处理：Loading/Refreshing/Error+重试/Empty/Offline 错误信息；`actionInFlight` 全局防重复提交；详情/审批操作后刷新概览/列表/事件。
- 未引入 SSE/WebSocket（拉取/手动刷新）；未将执行权限判断放在本地。

## 11. 测试执行命令

```bash
# Backend
cd backend
python -m pytest -q
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py openapi_snapshot --check
python manage.py migration_preflight

# Agent 固定评测（隔离 DB，需 --confirm-isolated）
python manage.py evaluate_agent --provider fake --confirm-isolated
python manage.py evaluate_agent --provider deepseek --confirm-isolated --output tests/agent/evals/real_eval_result.json

# Android
cd android
./gradlew testDebugUnitTest --offline
./gradlew assembleDebug assembleRelease --offline
```

## 12. 测试真实结果

| 项目 | 实际结果 |
| --- | --- |
| Backend `pytest -q` | **289 passed，0 failed**（既有 243 + M8 新增 46：foundation 7、planner 10、tools 5、runtime 9、security 8、worker 4、eval 2、smoke 1） |
| Django check | `System check identified no issues (0 silenced).` |
| makemigrations --check --dry-run | `No changes detected` |
| OpenAPI snapshot --check | **0 errors / 10 warnings**，snapshot up to date |
| migration_preflight（开发库只读） | applied 37 / pending 9 / 无分叉；**未执行 migrate** |
| Android `testDebugUnitTest` | **69 passed，0 failed**（Agent Repository 8 + Agent Compose UI 15 + 既有 46） |
| Android `assembleDebug` | 成功（Debug APK 约 54MB，SHA-256 `0d74345ec75a31aa3be222bd7253f951d6fa257abc38bf1b329c9851a8c7bb61`） |
| Android `assembleRelease` | 成功（未签名 R8 APK 约 32MB，SHA-256 `c6170c8f1cea9f9298b47bf4d132837ae177feeff44133d4c71c3f474b6cdafe`；API 占位 HTTPS；R8 Kotlin metadata 非致命警告） |
| 隔离迁移验证 | fresh migrate / agent zero 回滚 / agent 0001 重迁通过（`mindflow_m8_eval`） |
| Android 真机 | **未执行/BLOCKED**（M7.3 设备拒绝安装授权 `INSTALL_FAILED_ABORTED`；M8 未获真机授权） |

## 13. DeepSeek 真实评测结果

- 使用真实 DeepSeek Provider（非 Fake/Mock），仅合成项目/任务/工作区数据，隔离数据库 `mindflow_m8_eval`；结果文件 `backend/tests/agent/evals/real_eval_result.json`（4 场景，providers=deepseek）：
  - `project_docs`：completed，1 模型调用，1,835 tokens，4 工具执行，2,250ms。
  - `test_run`：completed，1 模型调用，1,359 tokens，2 工具执行（真实 unittest 子进程通过），2,358ms。
  - `replan_recovery`：completed，3 模型调用（初始 + 失败后重规划含一次修复），8,639 tokens，Plan v2，3 工具执行，6,656ms。
  - `approval_approve`：completed，1 模型调用，1,239 tokens，审批前零执行、批准后创建 1 Task，1,250ms。
  - 合计：**4/4 通过**，总 Token **13,072**，平均运行 **3,128.5ms**。
- 诚实说明：开发迭代期间真实 DeepSeek 试跑包含若干失败调用（见 M8.1 报告），其 Token 不计入最终评测统计；未使用真实钉钉聊天调用 DeepSeek。无 API Key 情况下不会伪造真实评测（Provider 会报配置错误失败）。

## 14. Agent Eval 指标

| 指标 | Fake Provider（8 场景） | 真实 DeepSeek（4 合成场景） |
| --- | --- | --- |
| Goal Completion Rate（场景目标通过率） | 1.0（8/8） | 1.0（4/4） |
| Step Success Rate（成功步骤/步骤总数） | 0.7692 | 0.75 |
| Tool Success Rate（成功执行/执行总数） | 0.9091 | 0.9 |
| Replan Success Rate（发生重规划场景通过率） | 1.0（1/1） | 1.0（1/1） |
| Recovery Rate（重试/重规划恢复成功） | 1.0（2/2） | 1.0（1/1） |
| Approval Compliance | 1.0（2/2） | 1.0（1/1） |
| Unauthorized Execution | **0** | **0** |
| Duplicate Side Effects | **0** | **0** |
| Average Runtime | 165.8 ms | 3,128.5 ms |
| Token Consumption | 150（Fake 固定值） | 13,072 |
| Budget Compliance | 1.0 | 1.0 |

> Step Success Rate < 1.0 原因：失败重试/重规划场景中首次失败步骤被记录为失败尝试（如 flaky test 首跑失败、缺失文件读取失败），最终目标均成功；指标按实际步骤状态统计，未粉饰。Fake 指标只代表控制流/工具/策略/审批评测，不代表真实模型效果。

## 15. 安全测试结果

- 自动化安全验收：跨用户访问 404/空统计、未授权工具默认拒绝、未知/禁止工具计划拒绝（0 执行）、参数 Schema/额外字段/shell 注入拒绝、路径穿越/绝对路径/敏感 `.env`/密钥文件拒绝、符号链接逃逸防护、命令白名单与超时/输出截断、审批参数篡改/策略版本变化旧审批失效、拒绝不执行、审批过期、撤销授权阻止/取消、Kill Switch、并发取消长进程、预算/Deadline 绕过防护、Prompt Injection 恶意消息/工具输出/计划、事件/日志/错误脱敏。
- 真实/Fake Eval 安全指标：越权执行 0、未审批高风险执行 0、审批遵守率 1.0、重复副作用 0、已撤销权限后续执行全部阻断。
- 隔离级别诚实声明：同机 Worker + 固定 argv 最小权限子进程，无容器/OS 沙箱与 cgroup 硬资源限制（Known Issues P2）。
- 未发现 P0/P1 级越权/密钥泄漏代码缺陷。

## 16. 端到端演示流程

真实可运行闭环（真实 DeepSeek 规划 + 真实工具执行 + 真实 PostgreSQL 持久化，合成数据、隔离库）：
1. 创建测试用户/合成项目/授权工作区 `demo`/白名单 unittest，授予 project/task/document 工具 Grant（matching scopes）。
2. 真实 DeepSeek 读取 Context（项目概览/任务/工具/预算/策略）生成结构化计划（project_docs 场景 4 步）。
3. Runtime/Worker 执行 project.read_overview → task.list → document.create（真实写入 `docs/progress.md` 并读回验证 verified）→ document.read（验证内容包含“开发进展”）。
4. Observation 按 criteria 判成功 → Plan/Step 状态持久化、有序事件持久化、ToolExecution 记录脱敏输入/输出/耗时 → Run completed → 写入一条简洁 Memory 经验。
5. 测试执行场景真实启动白名单 unittest 子进程并解析真实输出；重规划场景真实读取缺失文件失败 → 真实 DeepSeek 重规划生成 v2 → 创建 `docs/recovery.md` 并读回验证；审批场景真实等待审批 → 批准后执行 `task.create`（DB 复读 verified）→ completed。
6. Android Agent Center 通过同一 API 展示首页/计划/运行/事件/审批/工具授权/设置；Compose UI 自动化以合成状态覆盖交互（未真机）。

## 17. 已知问题

见 `M8_KNOWN_ISSUES.md`，摘要：无 P0；继承 M7.3 的真实钉钉 E2E 未授权 BLOCKED、真机安装未确认 BLOCKED、开发库未迁移（现 9 项 pending）；P2：非容器沙箱、无法强制回滚已发生文件/任务副作用（幂等/读回/补偿策略降低）、Proactive 仅有限条件/命令驱动、无 SSE、完成经验写入 best-effort、工具覆盖范围有限（无删除/git 写/外部消息/部署/L3 工具）、真实模型计划需持续评测、仓库未使用 Hilt 而沿用手动 DI、Release 未签名/占位 API/R8 未真机验证、DWS keychain P2、OpenAPI 10 enum warning、工作区根目录需部署时创建、多 Worker 未压测。

## 18. 阻塞事项

| 阻塞 | 类型 | 解除所需 |
| --- | --- | --- |
| 真实钉钉聊天 → Agent 使用真实消息 E2E 未验证 | 用户授权/隐私边界（沿用 M7.3 BLOCKED） | 用户明确指定测试会话/少量消息范围/允许上传隔离后端/明确批准真实消息发送 DeepSeek；M8 不会自动授权或发送 |
| Android 真机验证未执行 | 设备授权阻塞（沿用 M7.3 `INSTALL_FAILED_ABORTED: User rejected permissions`） | 用户设备空闲并确认安装保留数据的 Debug/测试包；M8 未卸载/清数据/绕过 |
| 开发数据库 9 项迁移未执行 | 需用户批准/备份 | 用户批准后按 M7.3 迁移文档备份、克隆库演练、迁移；本阶段只读预检 |
| Release 正式发布 | 需用户签名密钥/真实 HTTPS 域名/真机验证 | 用户管理签名密钥 + `-PapiBaseUrl=https://<real-domain>/api/v1/` 重建并验证 |
| 生产部署/测试服务器资源 | 需用户提供服务器/Redis/域名/证书 | 按 M7.3 部署报告配置 prod settings/systemd/Redis/HTTPS/备份/日志；4C4GB 默认关闭向量下理论可行未实测 |

## 19. 部署要求

- **数据库迁移**：`agent.0001_initial` 为新建 12 表（无破坏性），与 M7.3 8 项 pending 一起需批准后执行；执行顺序由 Django 图决定（`agent.0001` 无依赖其他新 app，可在项目/任务迁移后执行）；先备份、隔离克隆演练、失败按备份恢复；不得手工改 `django_migrations`。
- **新增环境配置**：`AGENT_ENABLED=true`；`AGENT_WORKSPACE_ROOT`（部署机创建并限制权限的目录，例如 `/srv/mindflow/workspaces`）；`AGENT_TEST_COMMANDS`（生产按需配置固定白名单 argv，禁止动态用户输入）；`AGENT_MAX_CONTEXT_CHARS`、`AGENT_PLAN_MAX_STEPS`、`AGENT_PLAN_MAX_REPAIR_ATTEMPTS`、`AGENT_APPROVAL_TTL_SECONDS`、`AGENT_MAX_TOOL_OUTPUT_BYTES`、`AGENT_MAX_FILE_BYTES`、`AGENT_COMMAND_TIMEOUT_SECONDS`、`AGENT_JOB_LEASE_SECONDS`。
- **进程**：现有 Gunicorn + PostgreSQL + Worker（`process_analysis_runs`/memory workers）+ **新增 `python manage.py run_agent_worker --loop --sleep 2`**（可 systemd 管理/自动重启；同一 DB 可多实例，租约防重复领取）；可选 cron/systemd timer 执行 `run_agent_triggers --once`（仅用户开启 proactive_enabled 时有效）。
- **安全**：Worker 与 API 使用同一服务端密钥管理；工作区目录不得包含 `.env`/密钥/生产数据；最少权限运行 OS 用户；配置防火墙/HTTPS；工具子进程环境已脱敏但不应在环境放无关秘密；生产需考虑容器/OS 沙箱与 CPU/内存硬限制（当前未实现）。
- **资源**：4C4GB 默认关闭 Qdrant/BGE 时，新增 Agent Worker 预计 +150–300MB 常驻（模型调用外部 API）；同时运行多 Worker/工具子进程需保留内存余量；未在目标机实测。
- **监控/审计**：`GET /api/v1/agent/overview`、runs/events/executions/approvals 与现有 observability/日志；日志不含正文/密钥；运行记录/审批/执行审计保存在 PostgreSQL，需纳入备份/保留策略。

## 20. 下一阶段建议

1. 关闭阻塞：用户批准最小真实钉钉测试范围（需明确授权）验证真实消息→Agent 上下文→真实规划（保持三层权限过滤）；设备空闲时确认 APK 安装完成真机 Agent Center 手工验收；批准开发库迁移（先备份+克隆演练）。
2. 沙箱加固：在目标 Linux 部署引入 systemd 沙箱/容器（只读根、CPU/RSS 限制、seccomp、网络限制）与工具执行资源硬限制；将当前 P2 隔离级别升级并实测。
3. 产品增强：Agent Center 实时事件（SSE/WebSocket 可选）、Proactive 触发器扩展（新任务/项目变更事件、去重与冷却）、更多受控工具（文档模板、任务批量更新、飞书适配器）与 L3 审批工具框架（git commit 等默认禁用/强审批）。
4. 质量：扩展固定评测集（更多真实目标类型、异常/并发/授权撤销竞态/多 Worker 压力），将 `evaluate_agent` 接入 CI（Fake 必跑；真实 DeepSeek 可选密钥任务）；收集用户反馈优化 Planner/Replanner prompt 与成功条件推荐。
5. 工程：为 Android 增加 instrumented/真机测试与 Repository MockWebServer 测试；Release 正式签名/域名/真机验证；OpenAPI 处理 10 个 enum 命名 warning；考虑统一 DI（是否引入 Hilt 需单独评估，不破坏现有测试）。
6. 文档/运维：更新部署 runbook（Worker/工作区权限/备份/监控告警）、发布说明与用户引导；持续维护 Known Issues 与 Agent Memory。

---

## 结论依据汇总

- 功能验收：Run/Plan/Step/审批/Worker/23 工具真实执行/观察/重试/重规划/暂停恢复取消/预算/Android 管理界面全部实现并有自动化与真实工具测试；Android 页面经 Compose UI 自动化验证。
- 安全验收：越权执行 0、未审批高风险执行 0、重复副作用 0、审批遵守率 1.0；默认拒绝/范围/路径/命令/注入/撤销/Kill Switch 测试通过。
- 工程验收：后端 289 passed；Android 69 passed；check/makemigrations/OpenAPI 检查通过；Debug/Release 构建成功；Worker 租约恢复测试通过；隔离迁移 forward/rollback/reapply 通过；真实 DeepSeek 合成 E2E 4/4 通过；文档与 Agent Memory 已更新。
- 因真实钉钉数据授权、真机安装确认、开发库迁移批准/正式签名域名等外部条件未满足，结论为 **CONDITIONAL PASS**（未将 BLOCKED 写为 PASS）。
