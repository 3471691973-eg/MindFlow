# MindFlow 文档索引

本目录是 MindFlow 的唯一文档中心。任何新文档都必须能从本页或上下游文档到达。

> **方向校正（2026-12-11）**：最终消息采集运行环境是 **Android 手机**；PC / Windows 用于开发与 DWS 研究。外部项目 **DWS**（DingTalk Workspace CLI，Go）是钉钉历史消息与实时订阅的核心技术来源；MindFlow 仓库内没有 DWS 代码。详见 [ADR-0009](decisions/0009-dws-as-dingtalk-collection-core.md)。
>
> **DWS Android Spike（2026-12-14）**：纯 Go CLI 编译/Android 真机运行、Mock、Keystore、App 内 Go 探针进程 IPC 已通过；SafeChat Android ABI、JNI/gomobile、完整 CLI App 内执行、真实钉钉历史/实时、前台服务仍未验证。详见 [Spike 报告](development/DWS_ANDROID_SPIKE_REPORT.md)。

## 阅读路径

### 新加入的工程师 / AI Agent

1. [README.md](../README.md) — 项目定位与技术栈
2. [AGENTS.md](../AGENTS.md) / [CLAUDE.md](../CLAUDE.md) — 工作规则
3. [architecture/OVERVIEW.md](architecture/OVERVIEW.md) — 系统架构与职责边界
4. [api/API_CONVENTIONS.md](api/API_CONVENTIONS.md) — 接口契约
5. [database/DATABASE.md](database/DATABASE.md) — 数据模型
6. [MVP_ROADMAP.md](MVP_ROADMAP.md) — 当前范围与优先级
7. [modules/INDEX.md](modules/INDEX.md) — 模块状态

### 按角色

| 角色 | 必读 |
| --- | --- |
| Android 开发 | 架构、API、Android 规范、安全、AI 规范（客户端部分） |
| 后端开发 | 架构、API、数据库、Django 规范、安全、AI 规范 |
| 平台接入 | 架构、INTEGRATIONS、安全、API |
| 测试 / 验收 | MVP_ROADMAP、WORKFLOW、模块文档 |
| AI Agent | AGENTS、CLAUDE、本页、任务相关模块文档 |

## 文档地图

| 路径 | 内容 | 状态 |
| --- | --- | --- |
| `architecture/OVERVIEW.md` | 系统架构、容器、流程、职责边界、失败处理 | 已设计（2026-12-14 DWS Android Runtime 桥实施校正） |
| `architecture/INTEGRATIONS.md` | DWS/钉钉/飞书/Android 采集能力、适配器、验证记录 | 已设计（DWS 核心；Android 真实 Runtime 桥已验证） |
| `api/API_CONVENTIONS.md` | 认证、响应、错误码、分页、全部核心接口与示例 | 已设计（M1 已实现） |
| `api/openapi.yaml` | drf-spectacular 生成的机器可读快照 | 已生成（2026-12-10） |
| `database/DATABASE.md` | 数据库规范、ER、表结构、索引、去重、隔离 | 已设计（M1 表已实现，迁移待执行） |
| `ai/AI_GUIDELINES.md` | DeepSeek 封装、Prompt、结构化输出、成本、安全 | 已设计（M1 已实现，真实模型未验证） |
| `security/SECURITY.md` | 认证、密钥、日志脱敏、限流、隐私、审计 | 已设计 |
| `development/ANDROID.md` | 包结构、MVVM、网络、Room、权限、通知、测试 | 已设计 |
| `development/BACKEND.md` | Django 分层、路由、事务、配置、测试 | 已设计 |
| `development/WORKFLOW.md` | 契约先行、联调、Mock、环境、交付、部署 | 已设计 |
| `development/GIT.md` | 分支、提交、PR、标签、敏感文件 | 已设计 |
| `development/MEMORY_DEPLOYMENT.md` | Qdrant/Embedding/Worker 部署、备份、重建、故障恢复 | 已设计（Windows 联调；生产未部署） |
| `development/DWS_ANDROID_SPIKE_REPORT.md` | DWS Android Spike 0–5 实验结果、阻塞与推荐架构 | 已实验（部分未验证） |
| `integrations/DWS_ANDROID_ARCHITECTURE.md` | DWS Android Runtime 架构、进程桥与限制 | 已实现（进程桥；AAR/JNI 未实现） |
| `integrations/DWS_UPSTREAM_SYNC.md` | DWS 上游 commit、Android 差异、升级步骤 | 已记录 |
| `integrations/DWS_DEPENDENCY_LICENSE_AUDIT.md` | DWS 依赖与许可证初版审计 | 初版（未完整 SPDX） |
| `integrations/DWS_ANDROID_MIGRATION_REPORT.md` | DWS Android 迁移与消息采集纵切面实施报告 | 部分完成（Native DWS Runtime 已验证；真实钉钉未授权） |
| `integrations/DWS_FULL_IMPLEMENTATION_REPORT.md` | DWS-M1–M6 完整实施报告（含命令、证据、阻塞项） | 部分完成（后端/Android 编译与单测通过；真实钉钉/SafeChat/AAR-JNI 受阻） |
| `MEMORY_E2E_AUDIT.md` | 真实环境代码审计、缺陷与修复 | 已完成 |
| `MEMORY_E2E_TEST_REPORT.md` | 真实 PostgreSQL/Qdrant/ONNX 端到端测试 | 已测试（真实基础设施工况） |
| `MEMORY_PERFORMANCE_REPORT.md` | 延迟、内存、4GB 容量规划 | 已测试（开发机） |
| `MEMORY_E2E_ACCEPTANCE.md` | 最终验收状态（含未验证项） | 有条件通过 |
| `modules/INDEX.md` | 模块清单、状态、负责人、文档链接 | 维护中 |
| `modules/_TEMPLATE.md` | 模块开发记录模板 | 已设计 |
| `modules/project-scaffold.md` | M0 工程骨架实现与验证记录 | 已测试（真机通过） |
| `modules/external-messages.md` | 外部消息 API、Room/Outbox、DWS Android 同步纵切面 | 开发中（真实 DWS Runtime 桥真机运行；真实钉钉采集未验收） |
| `modules/auth.md` | M1 用户认证实现记录 | 已测试（后端）；Android 登录页已实现（未联调） |
| `modules/ai-chat.md` | M1 AI 对话实现记录 | 已测试（后端 Mock）；Android 对话页已接入（未联调） |
| `modules/memory.md` | 长期记忆（自动写入 / Dreaming / 向量混合检索） | 已测试（后端 Mock + 真实 Qdrant/ONNX；Android 记忆页已接入，未联调） |
| `decisions/0007-memory-automation-and-vector-recall.md` | 记忆自动化与向量召回决策 | 已确定 |
| `decisions/0008-android-first-message-collection.md` | Android 手机作为消息采集入口；PC/Windows 仅开发 | 已被 ADR-0009 部分修订 |
| `decisions/0009-dws-as-dingtalk-collection-core.md` | DWS 作为钉钉采集核心；Android 真实 DWS Runtime 桥已运行 | 已确定（DWS 核心）/ 部分完成（Android 路线） |
| `screenshots/preview/index.html` | 五页面 Robolectric JVM 渲染预览（非模拟器截图） | 已生成 |
| `MVP_ROADMAP.md` | P0/P1/P2 范围、依赖、验收 | 已设计 |
| `decisions/` | ADR 技术决策记录 | 已设计 |

## 状态定义

文档与模块统一使用：

| 状态 | 含义 |
| --- | --- |
| 未开始 | 只有规划 |
| 已设计 | 方案、契约、验收标准完成，没有可运行实现 |
| 开发中 | 有部分代码，未完成 |
| 已实现 | 代码完成，测试未全部通过 |
| 已测试 | 自动化测试与必要人工测试通过 |
| 已验收 | 用户确认真机/真实场景可用 |

> 文档状态为“已设计”**不代表功能已存在**。以模块文档和代码为准。

## 决策状态

| 状态 | 含义 |
| --- | --- |
| 已确定 | 作为项目基线执行 |
| 待确认 | 已有推荐方案，但需要用户最终确认 |
| 待验证 | 依赖外部平台/环境，必须实测 |

所有“待确认/待验证”项记录在 [MVP_ROADMAP.md](MVP_ROADMAP.md#9-待确认与待验证事项) 和对应 ADR 中。

## 文档维护规则

- 一个主题只有一个事实来源，其他文档用链接引用，不复制全文。
- API 契约更新后，必须同步 Android DTO、后端 Serializer 和测试。
- 数据模型更新后，必须同步 ER 图、表说明和 migration。
- 新增技术决策写 ADR；不把决策散落在聊天记录里。
- 删除文档前确认没有链接引用，并更新本页。
- 避免为同一内容创建多个近义文件。
