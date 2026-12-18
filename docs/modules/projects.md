# 模块：项目（M7 最小模型）

> 状态：已测试（后端 Mock/隔离 PostgreSQL；Android 项目页/工作台真机手工验证通过）
> 优先级：P1
> 负责人：Claude Code
> 最后更新：2026-12-15（M7.1）
> 相关：[API §17.8](../api/API_CONVENTIONS.md) · [数据库 §13.2](../database/DATABASE.md) · [M7 模块](ai-intelligence.md) · [实施报告](../integrations/M7_AI_CONTEXT_INTELLIGENCE_IMPLEMENTATION_REPORT.md)

## 1. 模块目标

提供最小项目实体，让 AI 上下文检索/项目关联/项目动态有真实数据来源；AI 只做建议关联，未经用户确认不修改或创建正式项目。

## 2. 功能范围

### 2.1 包含

- `Project`：`name/description/goals/status/keywords`，用户隔离，软删除。
- API：列表/筛选/搜索、创建（同名 409）、详情、PATCH、软删除。
- 任务与 AI 洞察/候选可关联项目；项目动态聚合返回洞察/候选/任务及证据。

### 2.2 不包含

- 项目成员协作、仓库同步、文件管理、AI 自动修改项目资料、项目自动创建（洞察 `kind=project` 需用户确认后才创建）。
- Android 独立项目 CRUD 页面（现有 ProjectsScreen 仍为本地演示；项目动态在工作台展示）。

### 2.3 前置条件

- 已认证用户；迁移 `projects.0001_initial`（尚未对开发库执行）。

## 3. 依赖关系

| 方向 | 依赖对象 | 说明 |
| --- | --- | --- |
| 上游 | M1 用户 | 用户隔离 |
| 下游 | M7 AI 分析、任务 | 项目上下文/关联 |

## 4. 数据模型

`projects` 表见 [数据库 §13.2](../database/DATABASE.md)。`tasks.project_id`、`ai_insights.project_id`、`task_candidates.project_id` 均 `SET NULL`。

## 5. API 接口

| 方法 | 路径 | 用途 | 状态 |
| --- | --- | --- | --- |
| GET | `/api/v1/projects/` | 列表/`status`/`search`/分页 | 已实现 |
| POST | `/api/v1/projects/` | 创建 | 已实现 |
| GET/PATCH/DELETE | `/api/v1/projects/{id}/` | 详情/修改/软删 | 已实现 |
| GET | `/api/v1/messages/intelligence/project-feed?project_id=` | 项目动态+证据 | 已实现 |

## 6. 核心业务流程

用户创建项目并填关键词/描述 -> AI 分析会话时检索项目上下文 -> 按项目名/关键词/描述匹配给出 `project_status=suggested` -> 用户采纳候选时关联确认 -> 项目动态页通过 project-feed 追溯洞察/候选/任务及原始证据。

## 7. 异常处理

| 场景 | 错误码 | 行为 |
| --- | --- | --- |
| 项目不存在/跨用户 | `PROJECT_NOT_FOUND` | 404 |
| 同名项目 | `CONFLICT` | 409 |

## 8. 安全要求

所有查询按 `user` 隔离；AI 不自动修改项目；项目描述/目标作为不可信上下文注入 Prompt。

## 9. 测试用例

见 `backend/tests/test_m7_intelligence.py`：项目 CRUD/同名冲突/跨用户 404/任务越权项目 404/项目关联建议/项目动态 project-feed/接受候选确认关联。

## 10. 实际实现情况

`backend/apps/projects/`（models/serializers/api/views/urls/migration）；Android `BackendProjectDto`、dashboard 项目动态卡片。

## 11. 已知问题

现有 `ProjectsScreen` 仍使用本地演示项目数据，未连接到 `/projects/`；真实项目动态展示在工作台。

## 12. 后续待办

- Android 项目 CRUD/详情页接入真实接口。
- 项目级长期记忆/进展汇总增强。

## 13. 平台验证记录

不涉及第三方平台。

## 14. 变更记录

| 日期 | 变更 | 作者 | 验证 |
| --- | --- | --- | --- |
| 2026-12-15 | 新增最小项目模型与 API/关联/动态 | Claude Code | 后端 194 passed；Android 14 unit tests |

## 15. 完成检查

- [x] 契约/数据库/代码一致
- [x] 用户隔离测试
- [x] 错误码登记
- [x] 真机验收（手工 adb，见 M7.1 报告）


---

## 16. M7.1 数据源统一与真机验证（2026-12-15）

- Android `ProjectsScreen` 已完全改为后端 `/projects/` 与 `/messages/intelligence/project-feed`：项目列表/刷新/新建/项目动态（洞察/候选/任务/证据）；移除 MockData/Aurora 硬编码；真机验证项目列表与项目动态弹窗、证据展示。
- 项目创建 API/前端表单已接入并测试；OpenAPI 已覆盖 `/projects/`。
