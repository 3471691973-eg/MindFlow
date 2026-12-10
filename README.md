# MindFlow AI

MindFlow 是一款面向个人用户的私人 AI 助手。它通过用户授权的信息来源理解其工作与生活上下文，完成信息收集、消息统一管理、AI 理解与总结、任务提取、长期记忆和主动提醒。

> **当前阶段（2026-12-10）：工程规范与文档骨架。**
> 仓库中还没有 Android / Backend 业务代码，`android/` 与 `backend/` 的可执行骨架尚未创建。
> 本文档描述的是**目标状态**，所有“启动方式”在对应模块创建后才生效。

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
| 后端 | Python 3.12 + Django 5.2 LTS | 已确定 |
| 后端 API | Django REST Framework | 已确定 |
| 数据库 | **PostgreSQL 16** | 已确定（ADR-0001） |
| 缓存 / 消息代理 | Redis 7 | 已确定 |
| 异步任务 | Celery 5（MVP 单 worker，窄范围） | 已确定（ADR-0004） |
| AI 模型 | DeepSeek API（仅后端调用） | 已确定（ADR-0006） |
| API 风格 | RESTful，`/api/v1/` | 已确定 |
| 认证 | JWT（access + refresh） | 已确定（ADR-0002） |
| 接口文档 | Markdown 契约 + drf-spectacular 生成 OpenAPI | 已确定 |
| 后端部署 | Linux + Nginx + Gunicorn + systemd + HTTPS | 已确定 |

具体版本在创建骨架时锁定并写入依赖清单；未验证的版本号不作为事实。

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

## 快速开始（骨架建立后才生效）

### 后端

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
pip install -r requirements/dev.txt
cp .env.example .env        # 填入本地值，禁止提交
python manage.py migrate
python manage.py runserver
```

### Android

```bash
cd android
./gradlew assembleDebug
# 真机安装：adb install -r app/build/outputs/apk/debug/app-debug.apk
```

> 上述命令是目标形态，**当前尚不可执行**。不要用模板命令冒充已验证结果。

## 第一阶段 MVP

P0 范围、依赖与验收标准见 [docs/MVP_ROADMAP.md](docs/MVP_ROADMAP.md)。一句话概括：

> 在 Android 真机上完成“登录 → AI 对话 → 采集通知/分享 → 消息中心 → AI 提取任务并确认 → 基础记忆”的闭环。

钉钉/飞书的真实消息读取受企业应用审批和平台能力限制，必须先验证、如实记录，不能按“已接入”宣传。

## 协作方式

- 所有开发遵循 [AGENTS.md](AGENTS.md) 与 [WORKFLOW.md](docs/development/WORKFLOW.md)。
- 接口契约先行：先改 `docs/api/API_CONVENTIONS.md`，再实现两端。
- 分支、提交、PR 遵循 [GIT.md](docs/development/GIT.md)。
- 敏感信息（DeepSeek Key、数据库密码、平台凭证）永不入库。

## 许可证

待定（TBD），在仓库公开前确认。
