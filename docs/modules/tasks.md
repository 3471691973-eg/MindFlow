# 模块：任务提取与任务管理

> 状态：已测试（后端任务 API + 候选生命周期 + Android 任务页后端数据源真机手工验证）
> 优先级：P0
> 最后更新：2026-12-15（M7.1）
> 相关：[API §10.7/§11](../api/API_CONVENTIONS.md) · [数据库 §5.9](../database/DATABASE.md) · [消息模块](external-messages.md)

## 1. 模块目标

把外部消息中的可执行事项转成候选任务，经用户确认后进入待办；提供任务的创建、编辑、开始/暂停、完成、取消与软删除。AI 结果默认 `suggested`，不自动进入 `todo`。

## 2. 功能范围

### 2.1 包含

- 后端从 `message_insights(kind=task)` 生成 `suggested` 任务。
- 任务列表筛选（状态、优先级、截止时间、来源消息、搜索、排序）。
- 手动创建（`client_request_id` 幂等）、详情、编辑、确认、完成、取消、软删除。
- M7 任务候选 (`task_candidates`)：create/update/complete/cancel；采纳（可修改）后创建/更新正式任务；用户反馈与忽略抑制；任务新增 `project_id/assignee_type/assignee_name/due_expression/due_precision` 字段；`GET /tasks/?project_id=` 筛选。
- 用户隔离：所有查询按当前用户，跨用户 404。

### 2.2 不包含

- Android 任务完整列表/详情/编辑页面（当前仅在任务页展示后端 AI 任务列表，本地演示任务仍保留；真机未验证）。
- 任务提醒、重复任务、子任务、日历同步（P1）。
- AI 自动创建 `todo` 或自动完成（禁止）。

### 2.3 前置条件

- 已认证用户；消息分析命令已产出候选。
- 开发库需执行 `tasks.0001_initial`、`tasks.0002`（尚未对开发库执行）。

## 3. 依赖关系

| 方向 | 依赖对象 | 说明 |
| --- | --- | --- |
| 上游 | M2 AI、M3 消息 | 候选由消息分析产生 |
| 下游 | Android 任务页（未开始） | 复用 `/api/v1/tasks/` |
| 外部 | DeepSeek（仅分析阶段） | 后端持有 Key |

## 4. 数据模型

| 表 | 用途 | 本模块读/写 |
| --- | --- | --- |
| `tasks` | 任务本体 | 读写 |
| `external_messages` | 来源消息校验 | 只读 |
| `message_insights` | 候选来源 | 只读/更新状态 |

字段与索引以 [数据库文档 §5.9](../database/DATABASE.md) 为准。已实现模型包含 `source`、`ai_generated`、`client_request_id`、`completed_at`；`metadata` 尚未落库。

## 5. API 接口

| 方法 | 路径 | 用途 | 状态 |
| --- | --- | --- | --- |
| GET | `/api/v1/tasks/` | 列表/筛选/分页 | 已实现 |
| POST | `/api/v1/tasks/` | 手动创建（幂等） | 已实现 |
| GET | `/api/v1/tasks/{id}` | 详情 | 已实现 |
| PATCH | `/api/v1/tasks/{id}` | 编辑/状态转换 | 已实现 |
| DELETE | `/api/v1/tasks/{id}` | 软删除 | 已实现 |
| POST | `/api/v1/tasks/{id}/confirm` | `suggested → todo` | 已实现 |
| POST | `/api/v1/tasks/{id}/complete` | `todo/doing → done` | 已实现 |
| GET/POST | `/api/v1/messages/insights...` | 旧单消息候选列出/确认/忽略 | 已实现 |
| GET/POST | `/api/v1/messages/task-candidates...` | M7 上下文任务候选列表/详情/修改/采纳/忽略 | 已实现 |
| GET | `/api/v1/messages/feedback` | 采纳/修改/忽略反馈历史 | 已实现 |

## 6. 核心业务流程

```mermaid
sequenceDiagram
  participant W as process_external_messages
  participant DB as PostgreSQL
  participant U as 用户/Android
  W->>DB: 写入 message_insights(task, pending)
  U->>DB: POST /messages/insights/{id}/confirm
  DB-->>U: task(status=suggested, ai_generated=true)
  U->>DB: POST /tasks/{id}/confirm
  DB-->>U: task(status=todo)
  U->>DB: POST /tasks/{id}/complete
  DB-->>U: task(status=done, completed_at)
```

- 分析幂等：`(message, kind, fingerprint)` 唯一，重复分析不重复建候选。
- 确认幂等：同一候选重复确认返回同一任务/记忆。
- 创建幂等：`(user, client_request_id)` 部分唯一，重复 POST 返回 `200` + 原任务。

## 7. 异常处理

| 场景 | 错误码 | 用户可见行为 | 重试策略 |
| --- | --- | --- | --- |
| 任务不存在/跨用户 | `TASK_NOT_FOUND` | 404 | 不重试 |
| 非法状态转换 | `TASK_STATE_INVALID` | 409 + 提示 | 刷新后重试 |
| 来源消息不存在/越权 | `MESSAGE_NOT_FOUND` | 404 | 不重试 |
| 候选不存在/跨用户 | `INSIGHT_NOT_FOUND` | 404 | 不重试 |
| 截止时间格式错误 | `VALIDATION_ERROR` | 400 | 修正参数 |

## 8. 安全要求

- 用户隔离：所有 QuerySet 先按 `user=request.user` 过滤；软删除任务不返回。
- 敏感数据：任务正文来自用户消息；日志不打印正文。
- 凭证：AI Key 仅在后端；Android 不持有。
- 权限：仅任务所属用户可读写。

## 9. 测试用例

| 编号 | 类型 | 前置条件 | 步骤 | 期望结果 | 状态 |
| --- | --- | --- | --- | --- | --- |
| TC-01 | 接口 | 已认证 | 创建任务 | `201`，`todo/manual` | 通过 |
| TC-02 | 接口 | 相同 `client_request_id` | 重复创建 | `200` + 原任务 | 通过 |
| TC-03 | 接口 | 候选任务 | 确认候选 | 生成 `suggested` 任务 | 通过 |
| TC-04 | 接口 | 用户 A 候选 | 用户 B 确认 | `404 INSIGHT_NOT_FOUND` | 通过 |
| TC-05 | 接口 | todo 任务 | `doing → todo → done` | 状态机正确 | 通过 |
| TC-06 | 接口 | todo 任务 | PATCH `done` | `409 TASK_STATE_INVALID` | 通过 |
| TC-07 | 接口 | 他人消息 ID | 创建任务 | `404 MESSAGE_NOT_FOUND` | 通过 |
| TC-08 | 接口 | done 任务 | 再次 complete | `200`，`completed_at` 不变 | 通过 |
| TC-09 | Android | — | 任务页面 | 未开始 | 未执行 |

测试文件：`backend/tests/test_message_analysis.py`。

## 10. 实际实现情况

- 关键文件：`backend/apps/tasks/models.py`、`serializers.py`、`api/views.py`、`api/urls.py`、`apps/external_messages/analysis.py`。
- 迁移：`tasks.0001_initial`、`tasks.0002_task_ai_generated_task_client_request_id_and_more`（未对开发库执行）。
- 命令：`python manage.py process_external_messages --once`。
- 未实现：Android 任务 UI、提醒、`metadata` 字段、任务列表高级分页（Paging）。

## 11. 已知问题

| 问题 | 影响 | 临时处理 | 计划修复 |
| --- | --- | --- | --- |
| Android 任务页缺失 | 用户只能在 API 层操作 | 通过 `/tasks` 手工验证 | M5 UI 开发 |
| 开发库未迁移 | 本地接口不可用 | 使用隔离测试库 | 获授权后执行迁移 |

## 12. 后续待办

- [ ] Android 任务列表/详情/编辑/完成。
- [ ] 任务提醒与到期视图。
- [ ] 补 `metadata` 与更严格 CHECK（需新 migration）。

## 13. 平台验证记录

不涉及钉钉/飞书平台调用；AI 分析使用后端 LLM 客户端，测试使用 `FakeLLMClient`。

## 14. 变更记录

| 日期 | 变更 | 作者 | 验证 |
| --- | --- | --- | --- |
| 2026-12-14 | 后端候选提取与任务 API 初版 | Claude Code | 172 pytest passed |

## 15. 完成检查

- [x] 契约与实现一致（已实现子集）
- [x] 数据模型与 migration 一致
- [x] 用户隔离已验证
- [x] 错误码已登记
- [x] 日志无敏感内容
- [ ] 单元/接口/真机测试有结果（真机未执行）
- [x] 已知问题已记录
- [x] 模块索引状态已更新


---

## 16. M7.1 数据源统一与真机验证（2026-12-15）

- Android `TasksScreen` 已完全改为后端正式任务：列表/状态筛选/刷新/新建/详情/证据（`GET /tasks/{id}/evidence`）/开始/暂停/完成/取消；移除本地演示任务混入；真机验证任务列表、详情、证据与完成状态流转，前后端状态一致。
- `TaskSerializer` 新增 `project_name`；新增 `TaskEvidenceView` 与 `ResponseSerializer`；OpenAPI 快照已更新。
- 真机验证与遗留演示页标记见 [M7.1 验收报告](../integrations/M7_1_REAL_ENVIRONMENT_ACCEPTANCE_REPORT.md)。
