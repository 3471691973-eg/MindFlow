# 技术决策记录（ADR）

记录影响架构、契约或长期维护成本的决策。新增决策时复制以下结构创建 `<编号>-<slug>.md`，并更新本表。

```markdown
# ADR-000X: 标题

- 状态：已确定 / 待确认 / 待验证 / 已废弃 / 被 ADR-000Y 取代
- 日期：YYYY-MM-DD
- 决策者：<角色>

## 背景
## 决策
## 理由
## 后果
## 备选方案
## 复审条件
```

## 索引

| 编号 | 决策 | 状态 | 日期 |
| --- | --- | --- | --- |
| [0001](0001-use-postgresql.md) | 使用 PostgreSQL 16 作为主数据库 | 已确定 | 2026-12-10 |
| [0002](0002-api-response-and-auth.md) | API 响应格式与 JWT 认证 | 已确定 | 2026-12-10 |
| [0003](0003-monorepo-and-module-boundaries.md) | Monorepo 结构与模块边界 | 已确定 | 2026-12-10 |
| [0004](0004-celery-for-ai-processing.md) | MVP 引入窄范围 Celery | 已确定（可回退） | 2026-12-10 |
| [0005](0005-android-single-module-hilt.md) | Android 单模块 + Hilt | 已确定 | 2026-12-10 |
| [0006](0006-backend-only-llm-access.md) | 仅后端调用 LLM | 已确定 | 2026-12-10 |
| [0007](0007-memory-automation-and-vector-recall.md) | 记忆自动写入、Dreaming 与 Qdrant 向量召回 | 已确定（实现中） | 2026-12-11 |
| [0008](0008-android-first-message-collection.md) | Android 手机作为消息采集入口；PC/Windows 仅作开发环境 | 已确定 | 2026-12-11 |

## 已废弃的假设

- “以 PC / Windows 作为钉钉消息读取运行载体”：仓库审计未发现任何 PC / Windows 钉钉读取实现；该假设自 2026-12-11 起废弃。Windows 仅保留为开发工具链，详见 [ADR-0008](0008-android-first-message-collection.md)。

## 待确认决策

以下事项尚未形成 ADR，记录在 [MVP_ROADMAP.md](../MVP_ROADMAP.md#9-待确认与待验证事项)：

- 注册方式（邮箱 vs 手机号）
- 钉钉/飞书真实消息能力（待验证）
- 流式对话是否进入 MVP
- 部署服务器、域名、证书
- 对象存储选型
- 数据保留期限与合规要求
