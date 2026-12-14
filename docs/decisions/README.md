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
| [0008](0008-android-first-message-collection.md) | Android 手机作为消息采集入口；PC/Windows 仅作开发环境 | 已被 ADR-0009 部分修订 | 2026-12-11 |
| [0009](0009-dws-as-dingtalk-collection-core.md) | DWS 作为钉钉消息采集核心；Android 真实 DWS Runtime 桥已运行 | 已确定（DWS 核心）/ 部分完成（Android 路线） | 2026-12-11（2026-12-14 实施） |

## 已修正/废弃的假设

- **“MindFlow 仓库内不存在 DWS 代码”仍然成立**；但不能再表述为“不存在可迁移的钉钉读取项目”。外部项目 [DWS](https://github.com/DingTalk-Real-AI/dingtalk-workspace-cli) 已确认存在，是首选技术基础。
- **“Android 通知监听是主要采集方案”已废弃**：DWS 的历史消息读取与实时订阅是核心；通知监听/系统分享只作补充。
- **“以 PC / Windows 作为最终产品采集入口”已废弃**：PC/Windows 可用于开发和 DWS 研究，但最终采集入口是 Android。
- **“DWS 只是未经验证的假设”已废弃**：DWS 已有 Go 源码、历史读取、实时 Stream、认证、分页去重与 SafeChat 解密实现；但 Android 迁移与加密消息仍需验证。详见 [ADR-0009](0009-dws-as-dingtalk-collection-core.md)。
- **“DWS Android 完全未验证”已修正**：2026-12-14 Spike 已验证纯 Go 编译/真机运行、Mock、Android Keystore、App 内 Go 探针进程 IPC；SafeChat/JNI/真实钉钉/前台服务仍未验证。

## 待确认决策

以下事项尚未形成 ADR，记录在 [MVP_ROADMAP.md](../MVP_ROADMAP.md#9-待确认与待验证事项)：

- 注册方式（邮箱 vs 手机号）
- DWS Android 正式集成（JNI/AAR、SafeChat Android ABI、真实钉钉链路、前台服务）
- 企业加密消息正文可读性（Issue #1091）
- 钉钉/飞书真实消息能力（待验证）
- 流式对话是否进入 MVP
- 部署服务器、域名、证书
- 对象存储选型
- 数据保留期限与合规要求
