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
| `integrations/M7_AI_CONTEXT_INTELLIGENCE_IMPLEMENTATION_REPORT.md` | M7 多消息上下文 AI 理解与智能工作台完整实施报告 | 已测试（后端 Mock + 隔离 PostgreSQL；Android 编译/JVM 单测；真实 DeepSeek/真机未验证） |
| `integrations/M7_1_REAL_ENVIRONMENT_ACCEPTANCE_REPORT.md` | M7.1 真实环境联调、质量修复与产品一致性验收报告 | 有条件通过（真实 DeepSeek/真机/迁移/OpenAPI/Wrapper 已验证；真实钉钉 AI 端到端 BLOCKED） |
| `integrations/M7_2_REAL_BUSINESS_LOOP_ACCEPTANCE_REPORT.md` | M7.2 会话级授权、真实业务闭环与自动化质量验收报告 | 有条件通过（后端/Android 自动化、真实 DeepSeek 评估、隔离迁移验证；真实钉钉端到端与真机重装 BLOCKED） |
| `integrations/M7_3_ENVIRONMENT_READINESS_REPORT.md` | M7.3 环境核对与验收环境准备 | 已核对（自动化/隔离环境就绪；真实 E2E 需用户授权） |
| `integrations/M7_3_REAL_DINGTALK_E2E_REPORT.md` | M7.3 真实钉钉业务闭环验证 | BLOCKED（无用户指定的测试会话及真实数据发送 DeepSeek 授权；未使用真实聊天） |
| `integrations/M7_3_AUTHORIZATION_SECURITY_REPORT.md` | M7.3 会话授权与权限边界专项验证 | SECURITY_VERIFIED（自动化与隔离 PostgreSQL 并发测试；新增行锁修复） |
| `deployment/M7_3_BACKEND_DEPLOYMENT_READINESS_REPORT.md` | M7.3 数据库迁移只读审查与后端部署准备 | 已准备（开发库未迁移；4C4GB 理论可行未实测） |
| `release/M7_3_ANDROID_RELEASE_CANDIDATE_REPORT.md` | M7.3 Android 发布候选构建与真机验证报告 | 构建成功（Release 未签名/占位 HTTPS）；真机覆盖安装被设备拒绝 BLOCKED |
| `release/M7_3_RELEASE_NOTES.md` | M7.3 发布候选 Release Notes | 发布候选 `0.9.3-rc.1` |
| `release/M7_3_FINAL_ACCEPTANCE_REPORT.md` | M7.3 真实业务验收与发布候选最终报告 | 有条件通过（自动化/构建/审查通过；真实钉钉 E2E 与真机重装 BLOCKED；开发库未迁移） |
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
| `modules/ai-intelligence.md` | M7 多消息上下文理解、证据、任务候选与智能工作台 | 已测试（后端 Mock + 隔离 PostgreSQL；Android 编译/JVM 单测；真实模型/真机未验证） |
| `modules/projects.md` | 最小项目模型与项目动态 | 已测试（后端；Android 工作台展示） |
| `modules/conversation-authorization.md` | M7.2 会话级三层授权、Outbox/AnalysisRun 门禁、审计 | 已测试（后端/Android 自动化；隔离迁移；真实钉钉闭环 BLOCKED） |
| `architecture/CONVERSATION_AUTHORIZATION.md` | 会话级授权架构与服务端/客户端强制点 | 已设计并实现 |
| `development/M7_2_DEPLOYMENT_AND_MIGRATION_PREP.md` | M7.2 迁移预检、回滚与 4C4GB 部署准备 | 已准备（开发库未迁移） |
| `agent/M8_IMPLEMENTATION_BASELINE.md` | M8 实施基线（架构/复用/边界） | 已核对 |
| `agent/M8_ARCHITECTURE.md` | M8 Agent 架构（Runtime/Planner/Policy/Tools/Worker/Android） | 已实现并测试 |
| `agent/M8_API_DESIGN.md` | M8 Agent API 设计（Runs/Approvals/Tools/Grants/Policy/Triggers） | 已实现（OpenAPI 0 errors/10 warnings） |
| `agent/M8_DATABASE_DESIGN.md` | M8 Agent 12 张表与迁移/隔离验证 | 已生成（开发库未迁移，待 9 项） |
| `agent/M8_SECURITY_MODEL.md` | M8 授权/风险/审批/工具安全/隔离限制 | 自动化验证通过；非容器沙箱已声明 |
| `agent/M8_TOOL_CATALOG.md` | 25 个内置工具清单与范围/验证规则 | 已实现并测试 |
| `agent/M8_USER_GUIDE.md` | M8 后端/Worker/Android/权限/审批/停止/评测操作指南 | 已编写 |
| `agent/M8_KNOWN_ISSUES.md` | M8 已知问题与限制 | 已记录 |
| `agent/M8_0_AGENT_FOUNDATION_REPORT.md` | M8.0 Agent 基础架构与安全底座报告 | 已测试（隔离 PostgreSQL） |
| `agent/M8_1_PLANNER_REPORT.md` | M8.1 Planner/Context/Validator 报告 | 已测试（Fake + 真实 DeepSeek 4/4） |
| `agent/M8_2_TOOL_EXECUTION_REPORT.md` | M8.2 工具注册中心与安全执行报告 | 已测试（真实工具/安全边界） |
| `agent/M8_3_AUTONOMOUS_RUNTIME_REPORT.md` | M8.3 自主运行循环/审批/恢复/触发报告 | 已测试（场景一~四） |
| `agent/M8_4_ANDROID_AGENT_CENTER_REPORT.md` | M8.4 Android Agent Center 报告 | 已测试（8 Repository + 15 Compose UI） |
| `agent/M8_5_FINAL_ACCEPTANCE_REPORT.md` | M8 最终验收报告 | 有条件通过（真实钉钉 E2E/真机/开发库迁移 BLOCKED） |
| `agent/M8_6_BASELINE_AUDIT.md` | M8.6 基线复核与风险盘点 | 已核对（当前 303 后端/71 Android 基线） |
| `agent/M8_6_EXECUTION_SECURITY_REPORT.md` | M8.6 执行安全加固报告 | PASS（自动化安全验证；非完整 OS 沙箱边界已声明） |
| `agent/M8_6_WORKER_RELIABILITY_REPORT.md` | M8.6 Worker 稳定性与并发验证 | PASS（并发/崩溃窗口/租约/fencing/取消） |
| `agent/M8_6_AGENT_EVALUATION_REPORT.md` | M8.6 Agent 评测扩展报告 | PASS（Fake 42/42；真实 DeepSeek 5/5） |
| `agent/M8_6_DATABASE_MIGRATION_READINESS.md` | M8.6 迁移准备与隔离演练 | 隔离演练 PASS；开发库迁移 BLOCKED（10 pending，缺 pg_dump） |
| `agent/M8_6_ANDROID_READINESS_REPORT.md` | M8.6 Android 真机验收准备 | 自动化/构建 PASS（71 tests）；真机安装 BLOCKED 待批准 |
| `agent/M8_6_DINGTALK_AGENT_E2E_REPORT.md` | M8.6 钉钉→Agent E2E 准备 | 合成消息 E2E PASS；真实钉钉 BLOCKED |
| `agent/M8_6_DEPLOYMENT_READINESS_REPORT.md` | M8.6 部署与发布准备 | PASS（配置/方案/模板）；生产部署 BLOCKED |
| `agent/M8_6_FINAL_ACCEPTANCE_REPORT.md` | M8.6 最终验收报告 | 有条件通过（真实钉钉/真机/开发库迁移/生产部署 BLOCKED） |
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
