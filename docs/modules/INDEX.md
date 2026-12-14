# 模块索引

> 最后更新：2026-12-14
> 状态定义见 [docs/README.md](../README.md#状态定义)。
>
> **方向校正**：最终采集运行环境是 Android 手机；PC / Windows 用于开发与 DWS 研究。**DWS（DingTalk Workspace CLI，Go）是钉钉采集核心**；MindFlow 仓库内没有 DWS 代码。详见 [ADR-0009](../decisions/0009-dws-as-dingtalk-collection-core.md)。
>
> **DWS Android Spike（2026-12-14）**：纯 Go CLI 编译/真机运行、Mock、Keystore、App 内 Go 探针进程 IPC 已通过；SafeChat/JNI/真实钉钉/前台服务未验证。详见 [Spike 报告](../development/DWS_ANDROID_SPIKE_REPORT.md)。
>
> M0、M1、M6 后端已落地；Android 登录已真机联调，AI 对话与记忆页面已接入（未完整联调）；M3 处于开发中（后端消息 API + Room/Outbox/UI + 真实 DWS Runtime 桥 + 实时前台服务；Native DWS vdev/未登录真机通过；Mock 上传禁用）；M5 后端候选提取/任务 API 已实现并测试，Android 任务页未开始；M4/M7 仍未开始。M3 的正式采集仍需真实钉钉认证/历史/Stream、JNI、SafeChat 与前台服务真机验证。
> 模块状态为“已测试”时，以模块文档中的测试证据为准。

## P0 模块

| 模块 | 状态 | 优先级 | 依赖 | 设计与契约 | 模块文档 | 备注 |
| --- | --- | --- | --- | --- | --- | --- |
| 工程骨架（M0） | 已测试 | P0 | — | [架构](../architecture/OVERVIEW.md) | [project-scaffold.md](project-scaffold.md) | 后端 6 测试、Android 13 测试、iQOO Neo6 真机启动/五页面/健康检查通过；模拟器未验证 |
| 用户与认证（M1） | 已测试（后端） | P0 | M0 | [API §8](../api/API_CONVENTIONS.md#8-认证接口) | [auth.md](auth.md) | 注册/登录/JWT/黑名单；Android 登录页已实现，未联调 |
| AI 对话（M2） | 已测试（后端 Mock） | P0 | M1 | [API §9](../api/API_CONVENTIONS.md#9-ai-对话接口) · [AI 规范](../ai/AI_GUIDELINES.md) | [ai-chat.md](ai-chat.md) | 同步回复；真实 DeepSeek 未验证；Android 对话页已接入，未联调 |
| 钉钉 DWS 采集 + 消息中心（M3） | 开发中 | P0 | M1 | [API §10](../api/API_CONVENTIONS.md#10-消息接口) · [平台接入](../architecture/INTEGRATIONS.md) · [ADR-0009](../decisions/0009-dws-as-dingtalk-collection-core.md) | [external-messages.md](external-messages.md) | 后端消息 API/Room/Outbox/UI 纵切面已实现；真实 DWS Runtime 桥真机运行（Native vdev/未登录）；真实钉钉采集/JNI/SafeChat/前台服务未验收 |
| 系统分享（M4） | 未开始 | P0（补充） | M1、M3 | [API §10.3](../api/API_CONVENTIONS.md#103-消息上报通知与分享) | 待创建 | DWS 不可用时的补充入口 |
| 任务提取 + 任务管理（M5） | 开发中（后端） | P0 | M2、M3 | [API §10.7](../api/API_CONVENTIONS.md#107-ai-消息候选已实现后端) · [API §11](../api/API_CONVENTIONS.md#11-任务接口) | [tasks.md](tasks.md) | 候选提取/任务 API 已测试；Android 任务页未开始 |
| 基础记忆（M6） | 已测试（后端） | P0 | M1、M2 | [API §12](../api/API_CONVENTIONS.md#12-记忆接口) | [memory.md](memory.md) | 自动写入/Dreaming/向量混合检索；真实基础设施按 E2E 报告；Android 记忆页已接入列表/新增/删除，未联调 |
| 平台连接骨架 + 验证（M7） | 未开始 | P0/P1 | M1、M3 | [平台接入](../architecture/INTEGRATIONS.md) · [API §13](../api/API_CONVENTIONS.md#13-平台连接接口骨架) | 待创建 | 飞书/其它平台；钉钉 DWS 归 M3 |
| 部署与安全（M8） | 未开始 | P0 | M0–M6 | [WORKFLOW 部署流程](../development/WORKFLOW.md) · [安全](../security/SECURITY.md) | 待创建 | HTTPS |

## P1 候选

| 模块 | 状态 | 依赖 | 说明 |
| --- | --- | --- | --- |
| AI 流式对话 | 未开始 | M2 | SSE，保持同步接口兼容 |
| 消息摘要 | 未开始 | M2、M3 | 单条/每日汇总 |
| 图片/文件分享 | 未开始 | M4 | 对象存储 |
| 平台真实同步 | 未开始 | M7 + 审批 | 能力验证通过后 |
| 任务提醒 | 未开始 | M5 | 时区/免打扰 |
| 记忆自动提取 | 未开始 | M6 | 候选 + 用户确认 |
| 账号注销/导出 | 未开始 | M1 | 合规 |
| 审计日志 | 未开始 | M1 | 敏感操作 |
| CI + OpenAPI | 未开始 | M0 | 契约一致性 |

## P2 方向

| 方向 | 状态 | 说明 |
| --- | --- | --- |
| pgvector 语义记忆 | 未开始 | 数据量增大后 |
| AI 工具调用 | 未开始 | 白名单 + 确认 + 审计 |
| Web 管理端 | 未开始 | 复用 API |
| 多设备同步 | 未开始 | 冲突合并 |
| 企业/多租户 | 未开始 | 与个人版定位不同 |
| 中文全文检索 | 未开始 | 消息量增大后 |
| 端到端加密 | 未开始 | 需专门设计 |
| iOS | 未开始 | 不在当前范围 |

---

## 维护规则

- 每启动一个模块，创建 `<module>.md` 并更新本表。
- 状态变化必须同步本表与文档头部。
- “已实现”必须附测试结果；“已验收”必须有用户确认。
- 新增模块若改变依赖方向，必须更新架构文档。
