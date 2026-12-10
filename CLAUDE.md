# CLAUDE.md — MindFlow Claude Code 项目规则

> 本文件只补充 Claude Code 的工作方式。**通用规则以 [AGENTS.md](AGENTS.md) 为准，必须先读。**
> 二者冲突时，执行更严格、更保守的一方。

---

## 当前项目状态（2026-12-10）

- 阶段：**M0 骨架 + M1 后端（认证/AI 对话/长期记忆）已实现**；Android 仅骨架，M1 业务页面未接入。
- 已存在：`backend/` 的 `users`、`ai`、`memory` 模型/服务/API/测试；`docs/api/openapi.yaml`；M1 迁移文件。
- 已验证：后端 `pytest` **91 passed**；`manage.py check` 通过；OpenAPI 0 errors；Android 13 测试、iQOO Neo6 真机启动/健康检查通过。
- **迁移状态**：M1 迁移文件已生成，但**尚未对开发数据库执行**；测试使用隔离的 PostgreSQL 测试库。不要在开发库未迁移时声称登录/对话/记忆接口可用。
- **未验证**：真实 DeepSeek（本地无 Key，全部 Mock）、Android 登录/对话/记忆页面、模拟器启动。
- **不存在/未开始**：消息采集、任务、平台接入、CI、真实钉钉/飞书调用。
- 当前 Git 仓库**未提交 M1 变更**；未经用户明确授权，不要创建提交或推送。
- 区分“Mock 测试 / JVM 渲染 / 真机骨架 / 真实模型调用”，不要把四者混为“已验收”。

---

## 开始任务前的阅读顺序

1. `AGENTS.md`
2. `docs/README.md`
3. 任务相关文档：
   - 架构：`docs/architecture/OVERVIEW.md`
   - 平台：`docs/architecture/INTEGRATIONS.md`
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
