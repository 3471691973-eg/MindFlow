# MindFlow AI

MindFlow 是一款面向个人用户的私人 AI 助手。它通过用户授权的信息来源理解其工作与生活上下文，完成信息收集、消息统一管理、AI 理解与总结、任务提取、长期记忆和主动提醒。

> **当前阶段（2026-12-11）：后端 M1（认证/AI 对话/长期记忆）已实现；Android 仍为骨架。**
> `backend/` 已有用户、AI 对话、长期记忆的模型/服务/API/测试；`external_messages`、`tasks`、`integrations` 仍是空 app 壳。
> Android 只有健康检查与页面骨架，通知监听、系统分享、outbox、WorkManager 尚未实现。开发库迁移尚未执行。
> 结果以本文件“已验证状态”和各 [模块记录](docs/modules/INDEX.md) 为准。

## 运行环境与消息采集方向（2026-12-11 校正）

- **采集端是 Android 手机**：Kotlin + Jetpack Compose + Room + WorkManager；通知监听与系统分享是当前可依赖的入口。
- **PC / Windows 仅用于开发**：Django、Gradle、本地 PostgreSQL / Qdrant / Embedding 服务与测试，不是产品采集运行路径。
- **仓库内不存在 PC / Windows 钉钉读取实现**：没有 Windows API、DLL、桌面 Hook 或桌面客户端读取代码；不存在可直接迁移的采集器。审计与决策见 [ADR-0008](docs/decisions/0008-android-first-message-collection.md)。
- **采集范围由用户选择**：来源包、群聊、私聊或会话标题允许列表；默认不采集第三方应用；支持撤销与清理。
- **通知监听有明确边界**：只能读取通知，不能读取应用内聊天历史；通知可能被折叠、截断或关闭。不得描述为“读取全部钉钉消息”。
- **平台能力待验证**：钉钉 OpenAPI / DWS / Webhook、Android 官方 SDK 均未在本仓库实现或验证，不能按“已接入”宣传。
- **目标链路**：用户在 Android 正常使用钉钉 → 授权 MindFlow 采集指定范围 → 本地缓存/去重 → 上传后端 → AI 分析、长期记忆与任务提取 → App 展示并支持用户确认/编辑。

## 产品链路

```
用户信息采集 → 信息统一处理 → AI 理解 → 任务与记忆管理 → 主动服务
```

MindFlow 不是聊天机器人，也不是消息聚合器。核心价值在于把分散的信息变成可执行的上下文。

## 技术栈基线

| 层 | 技术 | 状态 |
| --- | --- | --- |
| Android | Kotlin + Jetpack Compose + MVVM | 已确定 |
| Android 网络 | Retrofit + OkHttp + kotlinx.serialization | 已确定 |
| Android 本地存储 | Room + DataStore | 已确定 |
| Android 异步/后台 | Coroutines + Flow + WorkManager | 已确定 |
| Android 依赖注入 | Hilt | 已确定（ADR-0005） |
| 后端 | Python 3.11.9 + Django 5.2.20 | 已确定（当前环境） |
| Android 工具链 | AGP 8.13.2 + Gradle 8.14.5 + Kotlin 2.2.21 + Compose BOM 2026.06.01 | 已确定 |
| Android SDK | compileSdk / targetSdk 36，minSdk 26，JDK 21 | 已确定 |
| 后端 API | Django REST Framework | 已确定 |
| 数据库 | **PostgreSQL 16** | 已确定（ADR-0001） |
| 缓存 / 消息代理 | Redis 7 | 已确定 |
| 异步任务 | Celery 5（MVP 单 worker，窄范围） | 已确定（ADR-0004） |
| AI 模型 | DeepSeek API（仅后端调用） | 已确定（ADR-0006） |
| API 风格 | RESTful，`/api/v1/` | 已确定 |
| 认证 | JWT（access + refresh） | 已确定（ADR-0002） |
| 接口文档 | Markdown 契约 + drf-spectacular 生成 OpenAPI | 已确定 |
| 后端部署 | Linux + Nginx + Gunicorn + systemd + HTTPS | 已确定 |

版本已锁定在 `android/gradle/libs.versions.toml` 与 `backend/requirements/*.txt`。升级时必须重新验证构建与测试。

## 仓库结构（目标）

```
MindFlow/
├── android/                 # Android 客户端（独立 Gradle 工程）
├── backend/                 # Django 后端（独立 Python 工程）
├── docs/                    # 全部项目文档（唯一事实来源）
│   ├── architecture/        # 总体架构与平台接入
│   ├── api/                 # API 契约与约定
│   ├── database/            # 数据模型与数据库规范
│   ├── ai/                  # AI 能力设计
│   ├── security/            # 安全规范
│   ├── modules/             # 模块索引与开发记录
│   ├── decisions/           # 技术决策记录（ADR）
│   ├── development/         # 前后端开发规范、工作流、Git 规范
│   └── MVP_ROADMAP.md       # 第一阶段路线图
├── .github/                 # PR 模板、后续 CI
├── .cursor/rules/           # Cursor Agent 规则入口
├── AGENTS.md                # 所有 AI Agent 通用开发规则
├── CLAUDE.md                # Claude Code 项目规则
└── README.md
```

**刻意不做的事：**

- 不设顶层 `integrations/` 代码目录。平台适配器必须运行在后端（或 Android 采集层）内部，代码归属见 [架构文档](docs/architecture/OVERVIEW.md) 与 [ADR-0003](docs/decisions/0003-monorepo-and-module-boundaries.md)。
- 不设顶层 `scripts/` 空目录。需要脚本时再创建，并遵循 [WORKFLOW](docs/development/WORKFLOW.md) 中的规则。
- Android 与后端不共享业务代码，只共享 API 契约与数据结构定义（OpenAPI / JSON 示例）。

## 文档导航

| 想了解 | 文档 |
| --- | --- |
| 系统架构、职责边界、核心流程 | [docs/architecture/OVERVIEW.md](docs/architecture/OVERVIEW.md) |
| 钉钉 / 飞书 / Android 采集能力与限制 | [docs/architecture/INTEGRATIONS.md](docs/architecture/INTEGRATIONS.md) |
| API 契约、错误码、请求响应示例 | [docs/api/API_CONVENTIONS.md](docs/api/API_CONVENTIONS.md) |
| 数据库命名、模型、索引、去重 | [docs/database/DATABASE.md](docs/database/DATABASE.md) |
| Android 工程规范 | [docs/development/ANDROID.md](docs/development/ANDROID.md) |
| Django 工程规范 | [docs/development/BACKEND.md](docs/development/BACKEND.md) |
| 开发、联调、测试、交付流程 | [docs/development/WORKFLOW.md](docs/development/WORKFLOW.md) |
| Git 分支与提交规范 | [docs/development/GIT.md](docs/development/GIT.md) |
| 安全规范 | [docs/security/SECURITY.md](docs/security/SECURITY.md) |
| AI 调用、Prompt、结构化输出 | [docs/ai/AI_GUIDELINES.md](docs/ai/AI_GUIDELINES.md) |
| 模块状态与文档模板 | [docs/modules/INDEX.md](docs/modules/INDEX.md) |
| 技术决策 | [docs/decisions/](docs/decisions/) |
| 第一阶段范围 | [docs/MVP_ROADMAP.md](docs/MVP_ROADMAP.md) |
| AI Agent 规则 | [AGENTS.md](AGENTS.md) / [CLAUDE.md](CLAUDE.md) |

文档总索引见 [docs/README.md](docs/README.md)。

## 快速开始

### 后端

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
pip install -r requirements/dev.txt
cp .env.example .env        # 填入本地值，禁止提交
python manage.py migrate
python manage.py runserver
pytest
```

### Android

```bash
cd android
./gradlew assembleDebug
./gradlew testDebugUnitTest
# 真机安装：adb install -r app/build/outputs/apk/debug/app-debug.apk
```

可选的真实后端 JVM 集成测试（需先启动后端）：

```bash
./gradlew :app:testDebugUnitTest -PmindflowIntegration=1 \
  --tests "com.mindflow.app.core.network.HealthApiIntegrationTest"
```

开发环境默认 API 地址：Android 模拟器使用 `http://10.0.2.2:8000/api/v1/`。真机（USB）推荐：

```bash
adb reverse tcp:8000 tcp:8000
cd android
./gradlew assembleDebug -PapiBaseUrl=http://127.0.0.1:8000/api/v1/
adb install -r app/build/outputs/apk/debug/app-debug.apk
```

该地址在首页明确展示，避免把模拟器地址误认为真实服务器。

## 已验证状态（2026-12-10）

| 验证项 | 结果 |
| --- | --- |
| 后端依赖安装（独立 venv） | 完成（Django 5.2.20 / DRF 3.18.3 等） |
| `manage.py check` / 初始迁移 | 通过；**M1 迁移文件已生成但未对开发库执行** |
| 后端测试 `pytest` | **156 passed**（M0 + M1 认证/AI/记忆，2026-12-11 实测） |
| `GET /api/v1/health/` | **200**，`status=ok`、`database=ok`、`version=0.1.0` |
| OpenAPI `/api/schema/`、Swagger `/api/docs/` | 200；M1 schema 生成 **0 errors** |
| M1 后端认证/AI/记忆 | 已实现并测试；真实 DeepSeek/Qdrant/ONNX 按 E2E 报告已联调；Android 未接入 |
| Android 通知监听/分享/outbox/WorkManager | **未实现**（仅设计；当前 Manifest 只有 `INTERNET`） |
| 后端消息/任务/平台接入 | **未实现**（`external_messages`、`tasks`、`integrations` 为空壳） |
| Android `assembleDebug` | 成功；APK 约 13 MB |
| Android 单元 + JVM 集成测试 | **13 passed**（4 ViewModel + 3 错误映射 + 1 真实后端 + 5 页面渲染） |
| APK 静态验收 | 包名 `com.mindflow.app`、`INTERNET`、启动 Activity `MainActivity` |
| 五页面 UI 预览 | 已生成：[JVM 预览页](docs/screenshots/preview/index.html)（Robolectric 渲染） |
| **真机安装/启动/五页面/健康检查** | **通过**：iQOO Neo6（V2196A，Android 15 / API 35），USB + `adb reverse`；页面显示“连接成功 / 数据库 ok” |
| 真机截图 | [真机截图拼图](docs/screenshots/device/contact-sheet.png)（部分帧可能处于页面切换动画） |
| 模拟器启动 | **未验证**：模拟器镜像未安装；真机已完成验证 |

说明：

- 本地验证使用**便携版 PostgreSQL 16.16**（仓库外），因为 Docker Desktop 服务启动需要管理员权限。生产仍使用 PostgreSQL 16。
- JVM 集成测试使用 Android 客户端的 Retrofit/Json 栈请求真实后端；真机联调已额外通过 USB `adb reverse` 完成。
- JVM 五页面截图用于快速查看 UI；真机截图来自 iQOO Neo6。
- 真机启动验证使用 `app-debug-usb.apk`（API 地址 `127.0.0.1:8000` + `adb reverse`）；默认 `app-debug.apk` 仍指向模拟器地址 `10.0.2.2`。

## 第一阶段 MVP

P0 范围、依赖与验收标准见 [docs/MVP_ROADMAP.md](docs/MVP_ROADMAP.md)。一句话概括：

> 在 Android 真机上完成“登录 → AI 对话 → 采集通知/分享 → 消息中心 → AI 提取任务并确认 → 基础记忆”的闭环。

钉钉/飞书的真实消息读取受企业应用审批和平台能力限制，必须先验证、如实记录，不能按“已接入”宣传。MVP 采集以 Android 通知监听/系统分享为主；平台 API 是增强，不是前置条件。通知监听只能读取通知文本，不承诺完整聊天记录或历史消息。

## 协作方式

- 所有开发遵循 [AGENTS.md](AGENTS.md) 与 [WORKFLOW.md](docs/development/WORKFLOW.md)。
- 接口契约先行：先改 `docs/api/API_CONVENTIONS.md`，再实现两端。
- 分支、提交、PR 遵循 [GIT.md](docs/development/GIT.md)。
- 敏感信息（DeepSeek Key、数据库密码、平台凭证）永不入库。

## 许可证

待定（TBD），在仓库公开前确认。
