# CLAUDE.md — MindFlow Claude Code 项目规则

> 本文件只补充 Claude Code 的工作方式。**通用规则以 [AGENTS.md](AGENTS.md) 为准，必须先读。**
> 二者冲突时，执行更严格、更保守的一方。

---

## 当前项目状态（2026-12-14）

- 阶段：**M0 骨架 + M1 后端（认证/AI 对话/长期记忆）已实现**；Android 已接入登录、AI 对话与记忆（登录已真机联调，AI/记忆页面已接入）；M3 消息域处于开发中（后端消息 API + Android Room/Outbox/UI + 真实 DWS Runtime 桥 + 实时前台服务；Native DWS vdev/未登录已真机验证）；M5 后端 AI 候选/任务 API 已实现，Android 任务页未开始。
- **方向校正**：消息采集的最终运行环境是 **Android 手机**；PC / Windows 是开发与 DWS 研究环境。外部项目 **DWS**（DingTalk Workspace CLI，Go）是钉钉历史消息与实时订阅的核心技术来源；MindFlow 仓库内没有 DWS 代码，但不能说“不存在可迁移项目”。详见 [ADR-0009](docs/decisions/0009-dws-as-dingtalk-collection-core.md)。
- 已存在：`backend/` 的 `users`、`ai`、`memory` 与 `external_messages`（消息源/外部消息/同步记录）模型/服务/API/测试；`docs/api/openapi.yaml`；M1 迁移文件。`tasks`、`integrations` 仍只是空 app 壳。
- 已验证：后端 `pytest` **172 passed**；`manage.py check` 通过；Android 编译与 11 个单测通过（JDK 21 / Gradle 8.14.5）；vivo V2196A 真机登录、DWS 页面、真实 DWS Runtime 桥（Native DWS vdev/未登录）通过；Mock 上传已隔离。AI 消息候选/任务 API、实时前台服务与 AI 候选 UI 已实现，但最新 APK 因 vivo 安装器限制未能重装真机验证。
- **长期记忆已升级**：自动写入（confidence/关系）、Dreaming、幂等操作队列、Qdrant 混合检索、审计与向量状态 API。真实 PostgreSQL + Qdrant 1.20.3 + BGE ONNX + 真实 DeepSeek 已在独立 `mindflow_e2e` 库完成端到端联调（30 次模型调用 / 22,208 tokens）；`MEMORY_VECTOR_ENABLED` 默认关闭。
- **迁移状态**：M1 迁移与 `memory.0003` 已生成，但**尚未对开发数据库执行**；测试使用隔离 PostgreSQL 测试库，真实联调使用独立 `mindflow_e2e` 库。不要在开发库未迁移时声称登录/对话/记忆接口可用。
- **未验证**：4 核/4GB 生产部署、Android 登录/对话/记忆与真实后端联调、Android 通知监听/分享/outbox、模拟器启动；SafeChat Android ABI、JNI/gomobile、真实钉钉历史/实时、前台服务长连接、企业加密消息；复合事实部分更新与反讽/引用语义仍需后续增强。
- **DWS Android Spike（2026-12-14）**：纯 Go 完整 CLI 已能在 Android arm64 编译并真机运行（需排除 native payload + `CGO_ENABLED=0`）；Android Keystore、App 内 Go 探针进程 IPC 已真机通过；完整 CLI 的 App 内执行尚未验证。详见 [Spike 报告](docs/development/DWS_ANDROID_SPIKE_REPORT.md)。
- **DWS Android 实施（2026-12-14）**：后端 `/messages/ingest`/列表/详情/同步记录/AI 候选/任务 API、Android Room/Outbox/WorkManager、DWS 页面、真实 DWS Runtime 桥（`libdwsbridge.so`，Native DWS vdev/未登录）、实时前台服务与 AI 候选 UI 已实现；Mock 上传已禁用。真实钉钉认证/历史/Stream、AAR/JNI、SafeChat、附件二进制仍受阻/未完成。详见 [完整实施报告](docs/integrations/DWS_FULL_IMPLEMENTATION_REPORT.md)、[迁移报告](docs/integrations/DWS_ANDROID_MIGRATION_REPORT.md) 与 [架构](docs/integrations/DWS_ANDROID_ARCHITECTURE.md)。
- **不存在/未开始/受阻**：AAR/JNI（当前是 nativeLibraryDir 进程桥）、SafeChat Android 库、真实钉钉认证/历史/Stream（BLOCKED）、Keystore 包裹 DWS DEK；`integrations` 后端 app；附件二进制；Android 任务页面；CI；真实钉钉/飞书调用。前台服务与外部消息 AI 候选/任务/记忆消费已实现但真机未验收。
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
