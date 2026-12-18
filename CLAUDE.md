# CLAUDE.md — MindFlow Claude Code 项目规则

> 本文件只补充 Claude Code 的工作方式。**通用规则以 [AGENTS.md](AGENTS.md) 为准，必须先读。**
> 二者冲突时，执行更严格、更保守的一方。

---

## 当前项目状态（2026-12-15，M7.2 验收）

- 阶段：**M0 骨架 + M1 后端（认证/AI 对话/长期记忆）已实现**；Android 已接入登录、AI 对话与记忆（登录已真机联调，AI/记忆页面已接入）；M3 消息域处于开发中（后端消息 API + Android Room/Outbox/UI + 真实 DWS Runtime 桥 + 实时前台服务；Native DWS vdev/未登录已真机验证）；M5 后端 AI 候选/任务 API 已实现，Android 任务页未开始。
- **方向校正**：消息采集的最终运行环境是 **Android 手机**；PC / Windows 是开发与 DWS 研究环境。外部项目 **DWS**（DingTalk Workspace CLI，Go）是钉钉历史消息与实时订阅的核心技术来源；MindFlow 仓库内没有 DWS 代码，但不能说“不存在可迁移项目”。详见 [ADR-0009](docs/decisions/0009-dws-as-dingtalk-collection-core.md)。
- 已存在：`backend/` 的 `users`、`ai`、`memory` 与 `external_messages`（消息源/外部消息/同步记录）模型/服务/API/测试；`docs/api/openapi.yaml`；M1 迁移文件。`tasks`、`integrations` 仍只是空 app 壳。
- 已验证：后端 `pytest` **172 passed**；`manage.py check` 通过；Android 编译与 11 个单测通过（JDK 21 / Gradle 8.14.5）；vivo V2196A 真机验证真实钉钉官方授权、35 个真实会话列表、单聊历史 37 条同步上传、实时订阅连接与前台服务监听/停止；Mock 上传已隔离。实时事件到达入库、SafeChat、AAR/JNI 未验证。
- **长期记忆已升级**：自动写入（confidence/关系）、Dreaming、幂等操作队列、Qdrant 混合检索、审计与向量状态 API。真实 PostgreSQL + Qdrant 1.20.3 + BGE ONNX + 真实 DeepSeek 已在独立 `mindflow_e2e` 库完成端到端联调（30 次模型调用 / 22,208 tokens）；`MEMORY_VECTOR_ENABLED` 默认关闭。
- **迁移状态**：M1 迁移与 `memory.0003` 已生成，但**尚未对开发数据库执行**；测试使用隔离 PostgreSQL 测试库，真实联调使用独立 `mindflow_e2e` 库。不要在开发库未迁移时声称登录/对话/记忆接口可用。
- **M7 已实现（2026-12-15）**：多消息上下文理解（预处理/会话上下文/混合检索/结构化 Schema 与证据校验/确定性置信度/项目建议关联/任务候选 create-update-complete-cancel/忽略抑制/记忆候选）、最小 `projects` 模型、`/api/v1/messages/analysis-runs|analysis-status|analysis-contexts|intelligence/*|task-candidates*|feedback` 与 `/api/v1/projects/`、Android 智能工作台（WorkbenchScreen + IntelligenceRepository）与任务页后端任务列表。验证：后端 **194 passed**（含新增 21 + 18 场景评估集 1，Mock + 隔离 PostgreSQL），`manage.py check`/`makemigrations --check` 通过；Android `assembleDebug` 与 **14 unit tests** 通过。未验证：真实 DeepSeek 调用、真实钉钉端到端分析、Android 真机工作台联调、开发库迁移（新增 `projects.0001`、`tasks.0003`、`external_messages.0003` 尚未执行）。详见 [M7 报告](docs/integrations/M7_AI_CONTEXT_INTELLIGENCE_IMPLEMENTATION_REPORT.md)。
- **M7.2 验收（2026-12-15）**：会话级授权系统（`ConversationAuthorization`/`ConversationAuthorizationEvent` + 迁移 0004，新会话默认未授权）、三层权限（采集/上传/AI）服务端与 Android 强制、撤销/暂停取消活跃 AnalysisRun 与 Outbox blocked、Android 会话管理 UI（授权/暂停/恢复/撤销二次确认/三层开关/同步状态）、Compose UI 自动化测试 21 项、任务拆分合并 Prompt v3（真实 DeepSeek 23 场景评估 Schema 100%/任务召回 15/15/拆分合并各 1.0）、检索固定评估 Recall@3 1.0（基线 0.8）、可观测性 API 与迁移预检命令。后端 **229 passed**、Android **39 tests**（含 21 UI）。**BLOCKED**：真实钉钉端到端（未指定测试会话授权，禁止自动授权）、本轮真机重装被设备拒绝 `INSTALL_FAILED_ABORTED`、开发库迁移（预检 8 项待迁移，未执行）。详见 [M7.2 验收报告](docs/integrations/M7_2_REAL_BUSINESS_LOOP_ACCEPTANCE_REPORT.md)。
- **M7.1 验收（2026-12-15）**：后端 **218 passed**；真实 DeepSeek **16 场景合成评估 + Provider 冒烟通过**（隔离库，合成消息；评估 16/16 Schema 通过、任务召回 10/10、负责人/时间/证据/洞察类型准确率 1.0、重复任务 0、平均 1631.8ms / 2774.2 tokens）；Android **15 unit tests + assembleDebug**；vivo V2196A/Android 15 真机手工验证工作台（摘要/候选接受修改忽略/证据/项目动态/分析状态/任务页/项目页/离线错误）；隔离数据库迁移/回滚/重迁通过；`openapi_snapshot` 0 errors/8 warnings；Gradle Wrapper 改官方 8.14.5 并验证。**仍 BLOCKED/未验证**：真实钉钉消息完整 AI 端到端（仅真实 DWS 消息自动入隔离库 50 条并排队，未送 DeepSeek；隔离库已删）、开发库迁移（仍未授权）、Android Instrumented 自动化测试、Linux/macOS Wrapper 实机。结论 **CONDITIONAL PASS**，详见 [M7.1 验收报告](docs/integrations/M7_1_REAL_ENVIRONMENT_ACCEPTANCE_REPORT.md)；可复用技能见 `.claude/skills/`。
- **M7.3 验收（2026-12-15）**：环境核对、权限边界专项加固（ingest/scheduler/pipeline 事务内授权行锁 `SELECT FOR UPDATE`、审计快照含有效权限）、Android 发布候选准备（`0.9.3-rc.1`/code 2，Release 开启 R8、Release 禁止明文、HTTPS 强制、未签名/占位 API 域名）、迁移只读审查 8 项（开发库未迁移）与部署准备。后端 **243 passed**（授权/权限测试 23 项，含并发）、Android **46 tests**（7 Repository 权限/重启测试 + 21 Compose UI）、check/makemigrations/openapi 检查通过；`assembleDebug` 与 `assembleRelease`（未签名）成功，Debug SHA-256 `23e62d9e…`、Release SHA-256 `8c180c07…`。**BLOCKED**：真实钉钉端到端（未获用户指定测试会话/真实消息发送 DeepSeek 授权，禁止自动授权）、真机覆盖安装被设备拒绝 `INSTALL_FAILED_ABORTED: User rejected permissions`、开发库迁移未批准、正式签名/真实 HTTPS 域名未提供。结论 **CONDITIONAL PASS**，详见 [M7.3 最终报告](docs/release/M7_3_FINAL_ACCEPTANCE_REPORT.md)。
- **M8 高自主个人 Agent（2026-12-15，CONDITIONAL PASS）**：新增 `apps.agent`（12 张表迁移 `agent.0001`，开发库未迁移；预检 9 项 pending）、DB-backed AgentJob Worker（`run_agent_worker`）、Context/Planner/Replanner/Plan Validator、Policy/Grant 默认拒绝与审批绑定、25 个内置工具（project/task/document/workspace/test 白名单固定 argv/git 只读；无 git 写/任意命令）、自主 Runtime（观察/重试/重规划/审批/取消/暂停恢复/预算/deadline/恢复/有限 Triggers/Memory 复用）、Kill Switch、用户隔离与幂等。测试：后端 **289 passed**（Agent 46 项）、Android **69 tests**（Agent Repository 8 + Agent Compose UI 15）、check/makemigrations/OpenAPI（0 errors/10 warnings）通过；真实 DeepSeek 合成评测 **4/4**（13,072 tokens）与 Fake 8/8 通过，越权执行/重复副作用 0；Android Debug/Release 构建成功（未签名/占位 API 沿用）；隔离库迁移前向/回滚/重迁通过。**BLOCKED**：真实钉钉 E2E（未授权，未发送真实聊天）、Android 真机验证（沿用设备拒绝安装）、开发库迁移未批准、Release 正式签名/域名未提供。详见 [M8 最终验收报告](docs/agent/M8_5_FINAL_ACCEPTANCE_REPORT.md)。
- **M8.6 加固与验收（2026-12-15，CONDITIONAL PASS）**：审批绑定 Plan/Grant 版本（迁移 `agent.0002`，开发库 pending 更新为 **10** 项）、Grant version、Worker 心跳线程 + lease fencing、运行中子进程进程树终止（POSIX/Windows）+ 隔离临时 HOME/TMP + POSIX rlimit 代码路径、`project.list_documents` 路径安全、密钥模式脱敏、取消/Kill Switch 执行状态一致、queued→failed/expired 修复。测试：后端 **303 passed**（Agent 60 项，新增 reliability 8/security +5/dingtalk_chain 1）、Android **71 tests**（Agent Repository 9 + Agent Compose UI 16）、OpenAPI 0 errors/10 warnings；评测 **Fake 42/42 + 真实 DeepSeek 合成 5/5**（越权/重复副作用/未授权上下文/未审批高风险/预算超限均 0；真实 14,218 tokens、P50 2593ms、P95 5483ms）；隔离库模拟旧结构 forward 10 项/回滚/重迁/逻辑备份恢复通过（旧用户+Memory 保留），开发库仍只读预检未迁移且本地缺 `pg_dump`；Debug/Release 构建成功（新 SHA-256；Release 未签名/占位域名）；合成钉钉→Agent 链路测试通过，真实钉钉 E2E/真机安装/开发库迁移/生产部署 BLOCKED。详见 [M8.6 最终报告](docs/agent/M8_6_FINAL_ACCEPTANCE_REPORT.md)。
- **未验证**：4 核/4GB 生产部署、Android 登录/对话/记忆与真实后端联调、Android 通知监听/分享/outbox、模拟器启动；SafeChat Android ABI、JNI/gomobile、真实钉钉历史/实时、前台服务长连接、企业加密消息；真实 DeepSeek M7 分析质量、Android 真机工作台、复合事实部分更新与反讽/引用语义仍需后续增强。
- **DWS Android Spike（2026-12-14）**：纯 Go 完整 CLI 已能在 Android arm64 编译并真机运行（需排除 native payload + `CGO_ENABLED=0`）；Android Keystore、App 内 Go 探针进程 IPC 已真机通过；完整 CLI 的 App 内执行尚未验证。详见 [Spike 报告](docs/development/DWS_ANDROID_SPIKE_REPORT.md)。
- **DWS Android 实施（2026-12-14）**：后端 `/messages/ingest`/列表/详情/同步记录/AI 候选/任务 API、Android Room/Outbox/WorkManager、DWS 页面、真实 DWS Runtime 桥（`libdwsbridge.so`）、实时前台服务与 AI 候选 UI 已实现；真实钉钉授权、会话列表、历史同步、实时连接真机验证；Mock 上传已禁用。实时事件到达、AAR/JNI、SafeChat、附件二进制仍未验证/未完成。详见 [完整实施报告](docs/integrations/DWS_FULL_IMPLEMENTATION_REPORT.md)、[迁移报告](docs/integrations/DWS_ANDROID_MIGRATION_REPORT.md) 与 [架构](docs/integrations/DWS_ANDROID_ARCHITECTURE.md)。
- **不存在/未开始/受阻**：AAR/JNI（当前是 nativeLibraryDir 进程桥）、SafeChat Android 库、Keystore 包裹 DWS DEK；`integrations` 后端 app；附件二进制；Android 任务页面；CI；真实钉钉/飞书调用。真实钉钉授权/会话/历史同步/实时连接已验证；实时事件到达未验证。
- 当前 Git 工作区含 M1/记忆等**大量未提交变更**；未经用户明确授权，不要创建提交或推送。
- 区分“Mock 测试 / JVM 渲染 / 真机骨架 / 真实模型调用”，不要把四者混为“已验收”。

---

## 运行环境与采集方向（强制）

- **最终采集端：Android 手机**。Kotlin + Compose + Room + WorkManager + 前台服务。
- **DWS 是核心**：外部项目 [DingTalk Workspace CLI](https://github.com/DingTalk-Real-AI/dingtalk-workspace-cli)（Go）提供历史消息读取（`chat message list/list-all/by-sender/mentions`、`chat thread list-replies`）与实时订阅（`event +listen-im`）、OAuth/token 刷新、分页去重、SafeChat 解密（**源码能力；Android 当前为 stub**）。它不在 MindFlow 仓库内，但**不是“不存在”或“未验证假设”**。
- **PC / Windows：开发与 DWS 研究环境**。用于 Django、Gradle、本地 PostgreSQL / Qdrant / Embedding、测试；不是最终产品采集入口。
- **通知监听/系统分享是补充**：用于 DWS 不可用或用户未授权场景；不得替代 DWS，也不得描述为完整聊天记录读取。
- **Android 迁移部分验证**：Spike 已验证纯 Go 完整 CLI 可在 Android arm64 编译并真机运行（需临时排除 native payload + `CGO_ENABLED=0`）、Android Keystore、App 内 Go 探针进程 IPC；**SafeChat Android ABI、JNI/gomobile、完整 CLI 的 App 内执行、真实钉钉历史/实时、前台服务仍未验证**。不得宣称“迁移完成”。详见 [Spike 报告](docs/development/DWS_ANDROID_SPIKE_REPORT.md)。
- **认证安全**：只走 DWS 官方授权；Android 用 Keystore 保存 token；**钉钉 token 不上传 MindFlow 后端**；不复制 Windows DPAPI 文件；禁止 Root/Hook/破解协议。
- **采集范围**：用户选择指定群聊/私聊；默认不采集全部聊天；支持撤销与清理。
- **加密消息**：Issue #1091 的“只能拿元数据、正文不可读”必须重新实测；无法解密时明确标记，不伪造正文。
- 本方向由 [ADR-0009](docs/decisions/0009-dws-as-dingtalk-collection-core.md) 固化；[ADR-0008](docs/decisions/0008-android-first-message-collection.md) 已被部分修订。

---

## 开始任务前的阅读顺序

1. `AGENTS.md`
2. `docs/README.md`
3. 任务相关文档：
   - 架构：`docs/architecture/OVERVIEW.md`
   - 平台：`docs/architecture/INTEGRATIONS.md`
   - DWS 迁移：`docs/integrations/DWS_ANDROID_ARCHITECTURE.md` / `DWS_UPSTREAM_SYNC.md` / `DWS_ANDROID_MIGRATION_REPORT.md`
   - 接口：`docs/api/API_CONVENTIONS.md`
   - 数据：`docs/database/DATABASE.md`
   - 规范：`docs/development/ANDROID.md` / `BACKEND.md` / `WORKFLOW.md`
   - AI：`docs/ai/AI_GUIDELINES.md`
   - 安全：`docs/security/SECURITY.md`
   - 模块：`docs/modules/INDEX.md` 与对应模块文档
4. `git status` + 现有代码实际结构

不要只读本文件就开始写代码。

---

## 项目关键事实（避免误判）

| 事项 | 事实 |
| --- | --- |
| 仓库模式 | Monorepo，但 Android 与后端依赖完全独立 |
| 后端数据库 | PostgreSQL 16，不是 MySQL，也不是 SQLite（本地也不例外，除非用户明确同意） |
| AI 调用位置 | 只在后端；Android 不得持有 DeepSeek Key |
| API 前缀 | `/api/v1/` |
| 响应格式 | 成功返回资源本身；错误返回 `{"error": {...}}`；不使用 `{code, data}` 包裹 |
| ID | 数据库 `bigint`，API JSON 中为整数 |
| 时间 | UTC 的 RFC 3339 字符串，如 `2026-12-10T09:31:00Z` |
| 认证 | JWT access + refresh，`Authorization: Bearer <access>` |
| 分页 | `page` / `page_size`，响应 `count/next/previous/results` |
| 用户隔离 | 所有查询按当前用户过滤；跨用户返回 404 |
| 消息去重 | 服务端唯一约束 + 客户端 `client_message_id` 幂等 |
| 消息域 app | 代码名 `apps.external_messages`（避免与 `django.contrib.messages` 冲突）；API 路径仍为 `/messages` |
| 平台接入 | 必须走适配器，不得写入消息核心业务 |
| 消息采集运行环境 | Android 手机为最终入口；PC / Windows 用于开发与 DWS 研究 |
| 钉钉采集核心技术 | 外部 DWS（Go）：历史消息 + 实时订阅；不是 MindFlow 仓库内代码 |
| DWS Android Spike 级别 | 纯 Go 编译/真机运行、Mock、Keystore、Go 探针进程 IPC 已通过；SafeChat/JNI/真实钉钉/前台服务未验证 |
| 采集范围 | 用户选择指定群聊/私聊；默认不采集全部聊天 |
| 通知监听边界 | 补充能力；只能读通知，不能读聊天历史；不能替代 DWS |
| 任务提取 | AI 结果默认 `suggested`，用户确认后才 `todo` |
| 文档状态 | 只用“未开始/已设计/开发中/已实现/已测试/已验收” |

完整依据见对应文档，不要凭本表替代阅读。

---

## 命令（当前可执行；设备验证需先安装镜像或连接真机）

```bash
# ---- Backend ----
cd backend
python -m venv .venv
.venv/Scripts/activate            # Windows Git Bash
pip install -r requirements/dev.txt
python manage.py migrate
python manage.py runserver
pytest

# ---- Android ----
cd android
./gradlew assembleDebug
./gradlew testDebugUnitTest
# 可选：请求本地真实后端（需先 runserver）
./gradlew :app:testDebugUnitTest -PmindflowIntegration=1
./gradlew connectedAndroidTest    # 需连接真机/模拟器；当前环境未验证

# ---- 文档检查（计划中）----
# 暂无自动化脚本；人工检查链接与一致性
```

执行前确认文件真实存在。命令失败时如实报告，不换一条命令“绕过”后宣称成功。

---

## Claude 特定工作方式

### 复杂任务先审计、再计划、再动手

- 涉及 3 个以上文件、接口契约、数据模型、认证、平台接入时，先输出只读审计与计划。
- 计划必须包含：影响文件清单、不改什么、测试方式、回滚思路。
- 等待用户确认后再编码（L3 强制，L2 建议）。

### 保持文档一致性

- 修改代码后，主动检查是否需要更新：模块文档、模块索引、API 契约、数据库文档、路线图。
- 新增模块时从 `docs/modules/_TEMPLATE.md` 复制，不要自创结构。
- 新增技术决策时在 `docs/decisions/` 建 ADR，并更新索引。
- 不制造“孤儿文档”：新文档必须能从 `docs/README.md` 或相关文档到达。

### 不越界

- 用户只要求“看一下/分析一下”时，只做只读审计，不改文件。
- 用户只要求 Android 改动时，不改后端（除非契约确实缺失，先报告）。
- 不顺手重构、不顺手升级依赖、不顺手格式化整个文件。
- 不用删除文件、清空目录、重置 Git 的方式“解决”问题。

### Git 与外部操作

- 默认不 `commit`、不 `push`、不建 PR、不改远端。
- 用户授权提交时：遵循 `docs/development/GIT.md`，只提交任务相关文件，提交信息使用 Conventional Commits。
- 不执行 `git reset --hard`、`git clean -fd`、强制推送等破坏性命令。
- 未经授权不调用付费 API、不部署、不改生产配置。

### 处理第三方平台问题

- 不根据记忆断言钉钉/飞书能力，必须查官方文档或实际验证。
- 无法联网验证时，明确写“未验证”，并给出验证步骤。
- 平台包名、事件名、权限 scope 都标注为“需在目标应用/企业确认”。

### 输出风格

- 先给结论，再给证据。
- 引用文件使用 `path:line` 或 Markdown 链接。
- 区分“已确认事实 / 推断 / 待验证”。
- 不使用“已完成”描述未运行验证的工作。

---

## 常用落点

| 要做什么 | 改哪里 |
| --- | --- |
| 新增 API | 先 `docs/api/API_CONVENTIONS.md`，再 `backend/apps/<domain>/api/`，再 Android DTO/Repository |
| 新增数据表 | `docs/database/DATABASE.md` → model → migration（需授权）→ 测试 |
| 新增 Android 页面 | `android/app/src/main/java/com/mindflow/app/feature/<feature>/` |
| 新增平台适配器 | `backend/apps/integrations/<platform>/`，实现统一接口 |
| 新增 Prompt | `backend/apps/ai/prompts/<name>/vN.md`，更新 AI 文档 |
| 新增模块记录 | `docs/modules/<module>.md` + `docs/modules/INDEX.md` |
| 变更技术选型 | `docs/decisions/` 新 ADR + 相关规范同步 |

---

## 禁止事项速查

- 不安装依赖、不迁移数据库、不提交、不推送、不改生产配置（未授权时）。
- 不修改契约却不改文档；不改文档却改契约语义。
- 不把密钥写进任何文件或命令输出。
- 不伪造测试/平台验证结果。
- 不把未验证功能标为完成。
- 不在 Android 中直连 DeepSeek 或持有平台 Secret。
- 不把平台逻辑塞进消息核心模块。
- 不把“MindFlow 仓库内没有 DWS 代码”误写成“不存在可迁移的钉钉读取项目”；DWS 是外部核心项目。
- 不把 Android 通知监听 / 系统分享当作 DWS 的替代品，或描述为完整聊天记录读取。
- 未完成正式集成前，不宣称 DWS Android 迁移完成。
- 不把临时 build tag 补丁描述为 DWS 上游正式支持 Android。
- 不把 Mock、命令帮助或编译通过写成真实钉钉历史/实时验证。
- 不把钉钉 token 上传 MindFlow 后端，或把 Windows DPAPI 凭证文件复制到 Android。
- 不默认采集全部聊天；采集范围必须由用户选择并可撤销。
