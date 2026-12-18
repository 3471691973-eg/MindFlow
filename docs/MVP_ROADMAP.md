# 第一阶段 MVP 路线图

> 状态：已设计（2026-12-15 M7 AI 上下文智能实施更新）
> 目标：在 Android 真机上完成一条可演示、可验证的个人 AI 助手闭环。
> 相关：[API 契约](api/API_CONVENTIONS.md) · [总体架构](architecture/OVERVIEW.md) · [平台接入](architecture/INTEGRATIONS.md) · [ADR-0009](decisions/0009-dws-as-dingtalk-collection-core.md)

---

## 1. MVP 定义

第一阶段不是“功能齐全的产品”，而是：

> **登录 → AI 对话 → 采集通知/分享 → 消息中心 → AI 提取任务并确认 → 基础记忆** 的真实闭环，部署在 HTTPS 后端上，能在 Android 真机演示。
>
> 2026-12-14 进度：后端认证/AI 对话/长期记忆/消息/AI 候选/任务 API 已实现并通过测试（172 passed）；Android 已接入认证/对话/记忆页面；DWS Android 已完成后端消息 API、Room/Outbox/WorkManager、DWS 页面、真实 DWS Runtime 桥（Native DWS vdev/未登录）、实时前台服务与 AI 候选 UI；Mock 上传已禁用；真实钉钉认证/历史/Stream、JNI/SafeChat 未完成；开发库迁移尚未执行。详见 [完整实施报告](integrations/DWS_FULL_IMPLEMENTATION_REPORT.md)。

2026-12-15 M7.2 实施：新增会话级三层授权（采集/上传/AI）、新会话默认未授权、服务端 ingest/scheduler/pipeline 强制与撤销阻断、Android 会话管理与 Outbox 门禁、Compose UI 自动化测试 21 项、任务拆分合并 Prompt v3 与真实 DeepSeek 23 场景评估、检索同义词/项目别名增强（Recall@3 1.0）、可观测性 API 与迁移预检；真实钉钉端到端、真机重装、开发库迁移仍 BLOCKED/未执行。详见 [M7.2 验收报告](integrations/M7_2_REAL_BUSINESS_LOOP_ACCEPTANCE_REPORT.md)。

2026-12-15 M7.1 验收：真实 DeepSeek 16 场景合成评估、Provider 异常测试、Android 真机工作台/任务/项目操作、隔离库迁移/回滚、OpenAPI 快照（0 errors）、Gradle Wrapper 官方分发均验证通过；Tasks/Projects/Welcome/Assistant 统一后端数据源；后端 218 项测试、Android 15 JVM 单测通过。真实钉钉消息完整 AI 端到端与开发库迁移仍 BLOCKED。详见 [M7.1 验收报告](integrations/M7_1_REAL_ENVIRONMENT_ACCEPTANCE_REPORT.md)。

2026-12-15 M7 实施：多消息上下文分析（预处理/增量上下文/混合检索/结构化 AI 理解/证据引用/项目建议关联/任务候选生命周期/记忆候选联动）、后端 API 与 Android 智能工作台（Overview/候选/证据/项目动态/分析状态）已实现并通过后端 194 项测试与 Android 编译/14 项 JVM 单测；真实 DeepSeek、Android 真机与开发库迁移未验证/未执行。详见 [M7 实施报告](integrations/M7_AI_CONTEXT_INTELLIGENCE_IMPLEMENTATION_REPORT.md)。

必须遵守：

- 每个平台能力按实际验证结果记录，不虚构。
- AI 提取的任务必须用户确认后才进入待办。
- 没有验证的功能不能标“已完成”。
- 一周是**激进目标**；优先保证 P0 闭环可运行，而不是把所有平台都接完。
- **DWS 是钉钉采集核心**：外部 Go 项目，提供历史消息与实时订阅；PC / Windows 仅用于开发与 DWS 研究。
- **Android 通知监听/系统分享是补充**，不能替代 DWS；不得描述为完整聊天记录。
- **Android 迁移部分验证（2026-12-14 Spike）**：纯 Go CLI 编译/真机运行、Mock、Keystore、App 内 Go 探针进程 IPC 已通过；SafeChat/JNI/真实钉钉/前台服务仍未验证。
- 采集范围由用户选择（指定群聊/私聊），默认不采集全部聊天；钉钉 token 不上传后端。
- 详见 [ADR-0009](decisions/0009-dws-as-dingtalk-collection-core.md)。

---

## 2. 优先级定义

| 级别 | 含义 | 处理方式 |
| --- | --- | --- |
| **P0** | 第一阶段必须完成，否则闭环不成立 | 一周内优先 |
| **P1** | 有时间再做，显著提升体验 | P0 稳定后 |
| **P2** | 后续版本，当前只记录 | 不在第一阶段承诺 |

---

## 3. P0 模块清单

### M0 工程骨架

| 项 | 内容 |
| --- | --- |
| 优先级 | P0 |
| 依赖 | 无 |
| 前端工作 | Gradle 工程、Hilt、主题、导航壳、`BuildConfig` 环境配置 |
| 后端工作 | Django 工程、settings 拆分、PostgreSQL/Redis 连接、`/health/`、异常/分页/日志基础 |
| API 需求 | `/health/`（非业务） |
| 测试要求 | 后端空库 migrate + health 测试；Android 构建成功、空首页可启动 |
| 验收标准 | 两端可独立启动；Android 能访问后端 health；无密钥入库 |

### M1 用户与认证

| 项 | 内容 |
| --- | --- |
| 优先级 | P0 |
| 依赖 | M0 |
| 前端工作 | 注册/登录页、Token 加密存储、自动刷新、退出、登录态路由 |
| 后端工作 | 自定义 User、注册/登录/刷新/退出、JWT、限流 |
| API 需求 | `/auth/register`、`/auth/login`、`/auth/refresh`、`/auth/logout`、`/auth/me` |
| 测试要求 | 注册重复邮箱、错误密码、过期 access 刷新、refresh 轮换、跨用户 401/404 |
| 验收标准 | 真机注册登录；杀进程后仍保持登录；access 过期自动刷新；退出后无法访问受保护接口 |

### M2 AI 对话

| 项 | 内容 |
| --- | --- |
| 优先级 | P0 |
| 依赖 | M1 |
| 前端工作 | 会话列表、会话页、消息气泡、输入发送、加载/错误状态 |
| 后端工作 | 会话/消息模型、上下文拼接、DeepSeek 客户端、用量记录、超时/重试 |
| API 需求 | `/ai/conversations`（创建/列表/详情）、`/ai/conversations/{id}/messages`（GET/POST） |
| 测试要求 | mock LLM 的成功/超时/非法输出；用户隔离；历史截断；配额 |
| 验收标准 | 真机连续对话；服务端保存历史；重启 App 可恢复；模型失败有明确提示且不丢用户消息 |

### M3 钉钉 DWS 采集 + 消息中心（Android）

| 项 | 内容 |
| --- | --- |
| 优先级 | P0 |
| 依赖 | M1 |
| 前置 spike | 已完成：纯 Go 编译/真机、Mock、Keystore、Go 探针进程 IPC；剩余：SafeChat Android ABI、JNI/gomobile/AAR、完整 CLI App 内执行、真实钉钉、前台服务 |
| 前端工作 | DWS Android Adapter（Go 核心 + Kotlin 壳）、DWS 官方授权与 Keystore、群/私聊列表与选择、历史消息同步、实时订阅、前台服务、Room outbox、WorkManager 上传、消息列表/详情/筛选；通知监听/系统分享作为补充入口 |
| 后端工作 | 消息来源/外部消息模型、`/messages/ingest` 入库去重、消息列表/详情、异步分析触发；DWS 字段标准化 |
| API 需求 | `/messages/ingest`、`/messages`、`/messages/{id}` |
| 测试要求 | DWS 历史分页/游标/去重/完整性；实时订阅/重连/去重；用户选择范围；加密消息失败标记；重复上报幂等；用户隔离；通知补充路径；真机钉钉验证 |
| 验收标准 | 用户完成 DWS 授权；能列出并选择指定群聊/私聊；历史消息可读取并可增量续传；实时订阅可接收指定范围事件；断线可重连；重复不重复；范围外不采集；加密消息明确标记；通知监听仅作为补充 |

> **历史读取与实时订阅必须分别验收**；只完成一条不得宣称迁移成功。正式 M3 前需要完成下文 DWS-M1–M5；Issue #1091 的企业加密场景需重新实测。无法解密时标记 `partial`，不伪造正文。
>
> 2026-12-14 Spike：完整 CLI 可在 Android arm64 编译/运行（需排除 native payload + `CGO_ENABLED=0`）；Android Keystore、App 内 Go 探针进程 IPC 已真机通过；SafeChat Android ABI、JNI/gomobile、真实钉钉历史/实时、前台服务仍待验证。详见 [DWS Android Spike 报告](development/DWS_ANDROID_SPIKE_REPORT.md)。
>
> 2026-12-14 实施：后端 `/messages/ingest`/列表/详情/同步记录/AI 候选/任务 API、Android Room/Outbox/WorkManager、DWS 页面与真实 DWS Runtime 桥（Native DWS vdev/未登录）、实时前台服务与 AI 候选 UI 已实现；后端测试与 Android 编译/单测通过；Mock 上传已禁用；真实钉钉认证/历史/Stream、JNI/AAR、SafeChat、附件二进制仍受阻/未完成。详见 [完整实施报告](integrations/DWS_FULL_IMPLEMENTATION_REPORT.md)。

### M4 Android 系统分享（补充入口）

| 项 | 内容 |
| --- | --- |
| 优先级 | P0（补充） |
| 依赖 | M1、M3（复用 ingest） |
| 前端工作 | `ACTION_SEND` 接收、预览确认页、登录态处理、上传状态 |
| 后端工作 | 复用 `/messages/ingest`，`source=android_share` |
| API 需求 | `/messages/ingest` |
| 测试要求 | 文本分享成功/取消/未登录；去重；超长文本 |
| 验收标准 | 从浏览器/其他 App 分享文本到 MindFlow，预览确认后出现在消息中心；取消不产生记录 |

> 系统分享是 DWS 不可用或用户主动补充时的入口，不承担完整消息采集。

### M5 AI 任务提取 + 任务管理

| 项 | 内容 |
| --- | --- |
| 优先级 | P0 |
| 依赖 | M2、M3 |
| 前端工作 | 从消息触发提取、建议任务列表、确认/拒绝、任务列表/详情/创建/编辑/完成/删除 |
| 后端工作 | 提取 Prompt + 校验 + 建议任务入库、任务状态机、CRUD、确认/完成接口 |
| API 需求 | `/ai/extractions/tasks`、`/tasks`、`/tasks/{id}`、`/tasks/{id}/confirm`、`/tasks/{id}/complete` |
| 测试要求 | 非法 JSON/非法枚举/无任务/多任务；状态机非法转换；归属；幂等；用户确认前不进入 todo |
| 验收标准 | 从一条消息提取出建议任务；用户确认后进入待办；完成任务有完成时间；拒绝不产生待办 |

### M6 基础长期记忆

| 项 | 内容 |
| --- | --- |
| 优先级 | P0 |
| 依赖 | M1、M2 |
| 前端工作 | 记忆列表/新增/编辑/归档/删除；在“我的”下入口 |
| 后端工作 | 三层模型、自动写入（confidence/关系）、Dreaming、幂等操作队列、Qdrant 向量召回、混合检索、审计 |
| API 需求 | `/memory/profile`、`/memory/entries`、`/memory/candidates`、`/memory/forget`、`/memory/dreaming`、`/memory/search`、`/memory/audit`、`/memory/vector/status` |
| 测试要求 | 自动写入/候选/丢弃、update/supplement/conflict、Dreaming 增量/幂等/隔离、向量同步/降级/回查、用户隔离、敏感拒绝 |
| 验收标准 | 明确长期信息自动入库；新事实替代旧事实；Dreaming 可恢复；语义召回可降级；编辑/删除立即生效 |

> 2026-12-11：后端代码与 Mock 测试通过（156）；真实 Qdrant 1.20.3、BGE ONNX、DeepSeek 已完成端到端联调；开发库迁移未执行，联调使用独立 `mindflow_e2e`。详见 [memory.md](modules/memory.md) 与 [E2E 测试报告](MEMORY_E2E_TEST_REPORT.md)。

### M7 平台连接骨架与能力验证（飞书 / 其它平台）

| 项 | 内容 |
| --- | --- |
| 优先级 | P0（骨架）/ P1（真实消息读取） |
| 依赖 | M1、M3 |
| 前端工作 | 连接列表/新增/测试连接、状态展示、失效提示 |
| 后端工作 | `PlatformConnection`、凭证加密、适配器接口、连接测试、Webhook 验签骨架、验证记录 |
| API 需求 | `/integrations/connections`（列表/新增/测试） |
| 测试要求 | 凭证加密/不回显、验签失败、适配器规范化单测、真实账号验证记录 |
| 验收标准 | 可保存连接并测试；失败有明确状态；文档如实记录平台实际能力与限制 |

> 钉钉 DWS 采集属于 M3，不在 M7 重复实现。M7 只处理飞书/其它平台的连接与能力验证；真实消息读取取决于企业审批与权限，若验证通过再按 P1 实现。DWS 的钉钉 token 不进入后端 `PlatformConnection`。

### M8 部署与安全基线

| 项 | 内容 |
| --- | --- |
| 优先级 | P0 |
| 依赖 | M0–M6 |
| 前端工作 | release 配置、HTTPS base URL、关闭明文与备份 |
| 后端工作 | Linux + Nginx + Gunicorn + systemd、`.env`、HTTPS、备份、日志脱敏 |
| API 需求 | 无新增 |
| 测试要求 | 线上健康检查、登录/对话/上报冒烟、HTTP 跳转 HTTPS、密钥检查 |
| 验收标准 | 真机通过 HTTPS 使用完整闭环；服务器重启后服务恢复；备份可执行 |

---

## 4. 依赖关系

```mermaid
flowchart LR
  M0[M0 工程骨架] --> M1[M1 认证]
  M1 --> M2[M2 AI 对话]
  M1 --> M3[M3 通知采集 + 消息中心]
  M3 --> M4[M4 系统分享]
  M2 --> M5[M5 任务提取 + 任务管理]
  M3 --> M5
  M2 --> M6[M6 基础记忆]
  M3 --> M7[M7 平台连接骨架]
  M1 --> M7
  M1 --> M8[M8 部署与安全]
  M2 --> M8
  M3 --> M8
  M5 --> M8
  M6 --> M8
```

---

## 5. P1（有时间再做）

| 模块 | 内容 | 依赖 | 验收要点 |
| --- | --- | --- | --- |
| AI 流式对话 | SSE/分块输出，降低等待感 | M2 | 断线可恢复；不破坏同步接口 |
| 消息 AI 摘要 | 单条/批量摘要、每日汇总 | M2、M3 | 异步生成；失败可见 |
| 图片/文件分享 | `image/*`、PDF 上传与预览 | M4 | 大小/类型校验；对象存储 |
| 平台真实消息同步 | 钉钉/飞书事件订阅与增量拉取 | M7 + 审批 | 能力验证通过；限制如实记录 |
| 任务提醒 | WorkManager/本地通知或服务端推送 | M5 | 权限、时区、免打扰 |
| 批量确认任务 | 一次确认多条建议 | M5 | 逐条结果 |
| 消息分页/搜索增强 | Paging 3、中文检索 | M3 | 大数据量不卡顿 |
| 记忆自动提取 | 确定性置信度 + 自动写入/候选 | M6 | 已实现（后端）；高风险/不确定仍进候选 |
| 账号注销/数据导出 | 删除个人数据、导出 | M1 | 合规、异步清理 |
| 审计日志表 | 敏感操作可追溯 | M1 | 追加写、保留期 |
| OpenAPI + CI | 生成契约、lint/test 工作流 | M0 | 代码与文档一致 |
| 安全加固 | 证书固定、secret scanning | M8 | 有评估与回滚 |
| 头像/主题 | 个性化 | M1 | 不阻塞核心 |

---

## 6. P2（后续版本）

| 方向 | 内容 | 说明 |
| --- | --- | --- |
| 语义记忆 | Qdrant 向量召回 + 混合检索 | 后端已实现，默认关闭；真实 Qdrant 待部署验证 |
| AI 工具调用 | 日历、待办、消息发送 | 必须白名单 + 逐次确认 + 审计 |
| 主动服务 | 定时摘要、智能提醒策略 | 依赖稳定的数据与用户习惯 |
| Web 管理端 | 会话/任务/记忆管理 | 与移动端共享 API |
| 多设备同步 | 冲突合并、端到端同步 | MVP 单设备为主 |
| 企业/多租户 | 组织、角色、权限 | 与个人版定位不同 |
| 中文全文检索 | 分词扩展、搜索排序 | 消息量增大后 |
| 端到端加密 | 本地加密、密钥管理 | 复杂，需专门设计 |
| iOS 客户端 | 独立开发 | 不在当前范围 |

---

## 7. 明确不做（MVP 非目标）

- 以 PC / Windows 作为最终产品采集入口（DWS 研究可用，但产品入口是 Android）。
- 用 Android 通知监听替代 DWS，或把通知监听描述为完整聊天记录读取。
- 通过无障碍自动化、Hook、Root、破解协议等非官方手段读取钉钉消息。
- 全量读取微信/钉钉/飞书私人聊天记录。
- AI 自动发送消息、删除数据、支付、调用外部写接口。
- 多租户企业权限、组织架构同步。
- 复杂 RAG、多模型路由、跨用户共享记忆。
- 第三方 Embedding API（用户记忆正文只允许本地 Embedding 服务）。
- 实时协同、多设备冲突合并。
- 自建模型推理。
- Web 管理后台、iOS。

---

## 8. 一周执行顺序（建议）

| 天 | 重点 | 产出 |
| --- | --- | --- |
| D1 | M0 + M1 | 两端骨架；注册/登录/刷新打通 |
| D2 | M2 | 真机 AI 对话闭环，历史持久化 |
| D3 | M3 | 通知监听 + outbox + 消息入库/列表 |
| D4 | M4 + M6 | 系统分享；基础记忆 CRUD 与注入 |
| D5 | M5 | 任务提取 + 确认 + 任务管理 |
| D6 | M7 + 联调 | 平台连接骨架/验证；修复联调问题 |
| D7 | M8 + 验收 | 部署 HTTPS、真机全流程、文档与报告 |

说明：

- 这是理想排期；任何一天延期，优先砍 P1 和平台真实同步，不砍 P0 闭环。
- 平台审批不可控，不能把它放在关键路径上。
- AI 调通可能反复，预留缓冲。

---

## 9. 待确认与待验证事项

| 事项 | 当前建议 | 状态 | 影响 |
| --- | --- | --- | --- |
| 注册方式 | 邮箱 + 密码 | 待确认 | 国内用户体验；短信服务成本 |
| 数据库 | PostgreSQL 16 | 已确定 | 托管服务需确认 |
| Celery | MVP 引入，窄范围 | 已确定（可回退） | 部署复杂度 |
| Android 模块化 | 单模块 + 分包 | 已确定 | 后续拆分成本 |
| Android DI | Hilt | 已确定 | 新增依赖 |
| DWS 源码能力 | 已审计：Go；历史读取、实时订阅、认证、分页去重、SafeChat | 已确认（源码） | M3 技术基础 |
| DWS 纯 Go 编译到 Android | 临时 build tag 补丁 + `CGO_ENABLED=0` 已验证完整 CLI | 已验证（部分） | M3 前置 |
| DWS CGO/NDK 编译 | 需安装 NDK；未验证 | 待验证 | JNI/AAR 前置 |
| SafeChat Android ABI 库 | 供应商是否提供、许可证与分发 | 待验证 | 加密消息可读性 |
| Android Keystore 承接 DWS token/DEK | API 已在 App 内验证；正式 CredentialStore 未实现 | 部分验证 | 认证安全 |
| 企业加密消息正文 | 目标企业实测；Issue #1091 无公开修复结论 | 待验证 | 核心可用性 |
| 飞书/其它平台消息读取 | 先验证 + 审批 | 待验证 | M7 方案 |
| 平台应用类型/回调备案 | 由目标企业决定 | 待确认 | 接入周期 |
| 流式对话 | P1 | 待确认 | 体验与实现成本 |
| 部署服务器/域名/证书 | 用户提供 | 待确认 | 上线时间 |
| 对象存储 | P1 再选 | 待确认 | 图片/文件功能 |
| 数据保留期限 | 默认策略见数据库文档 | 待确认 | 合规 |
| AI 日配额/预算 | 100 次/天/用户 | 待确认 | 成本 |
| 隐私政策/用户协议 | MVP 简版 | 待确认 | 合规上线 |

---

## 10. 风险清单

| 风险 | 概率/影响 | 说明 | 缓解 |
| --- | --- | --- | --- |
| 平台无法读取私人消息 | 高/高 | 企业权限/机器人/API 只能访问有限会话 | 以 DWS 为主；平台能力如实标注；不承诺全量 |
| 企业审批周期长 | 高/高 | 回调、权限、IP 白名单 | 不放入关键路径；先做 DWS spike |
| 把通知监听当作完整消息读取 | 高/高 | 通知可能缺失、截断；不是 DWS 替代 | 文档与验收明确边界；产品文案禁用“全部消息” |
| 误把 OpenHarmony/纯 Go 编译当作完整 Android 支持 | 高/高 | 纯 Go 编译/真机已验证，但 CGO/NDK/JNI/SafeChat 未验证 | 以 [ADR-0009](decisions/0009-dws-as-dingtalk-collection-core.md) 与 Spike 报告为准；逐级验收 |
| DWS Android 编译失败/原生库缺失 | 高/高 | 无 Android Keystore 专用后端（文件 DEK 可用）；SafeChat 无 Android ABI | 分阶段：先 stub/纯 Go + Keystore 包裹 DEK，再补原生库 |
| 企业加密消息正文不可读 | 高/高 | Issue #1091；策略/密钥/权限限制 | 明确标记 `partial`；不伪造正文；目标企业实测 |
| Android 长连接被系统杀死 | 中/高 | 后台限制、电池优化 | 前台服务、重连、用户引导 |
| 通知被截断/关闭 | 中/高 | OEM 限制、用户设置 | 如实说明；仅作补充 |
| AI 输出不稳定 | 中/中 | JSON 非法、幻觉 | 校验、重试、人工确认 |
| AI 成本/延迟 | 中/中 | 长上下文、重试 | 配额、截断、超时、监控 |
| 一周范围过大 | 高/高 | 个人开发 + Agent | 严守 P0；砍 P1；按闭环验收 |
| 安全/隐私事故 | 低/高 | 消息与凭证高度敏感 | 隔离、加密、脱敏、最小权限 |
| 文档与代码漂移 | 中/中 | 快速迭代 | 契约先行、DoD、文档检查 |
| PostgreSQL 托管不熟 | 低/中 | 运维经验 | 选成熟托管；备份演练 |
| Windows 开发/Linux 部署差异 | 中/低 | 路径、编码、依赖 | 容器化或明确部署脚本 |

---

## 11. 第一阶段验收清单

- [ ] 真机注册、登录、刷新、退出正常。
- [ ] AI 对话可连续进行，历史持久化，失败有提示。
- [ ] DWS 授权成功；钉钉 token 存 Android Keystore，不上传后端。
- [ ] 能列出并选择指定群聊/私聊；范围外不采集。
- [ ] DWS 历史消息可读取、分页、去重、增量续传。
- [ ] DWS 实时订阅可接收指定范围事件，断线可重连。
- [ ] 加密消息无法解密时明确标记，不伪造正文。
- [ ] 通知监听/系统分享仅作为补充；不宣称完整聊天记录。
- [ ] 采集运行于 Android 手机；PC / Windows 不参与最终产品采集。
- [ ] 系统分享文本可预览、确认、上传。
- [ ] 消息列表/详情可用，重复上报不重复。
- [ ] AI 从消息提取建议任务；用户确认后进入待办。
- [ ] 任务创建/编辑/完成/删除可用，状态机正确。
- [ ] 记忆新增/编辑/删除可用，并影响对话上下文。
- [ ] 平台连接可保存/测试，能力与限制如实记录。
- [ ] HTTPS 部署可用，Android release 无明文、无密钥。
- [ ] 日志无消息正文/Token/凭证。
- [ ] 模块文档状态与实际一致，交付报告有真实验证结果。

---

## 12. DWS Android 下一阶段任务（DWS-M1–DWS-M6）

> 本节任务用于 **DWS Android 正式集成**，与上文产品模块 M1–M8 编号无关；为避免混淆，统一使用 `DWS-Mx`。
> 2026-12-14 Spike 0–5 已完成初步验证；以下任务从 Spike 结束处继续。不得跳过前置任务直接进入 DWS-M6。

| 任务 | 状态 | 依赖 | 目标 |
| --- | --- | --- | --- |
| DWS-M1 Go/Kotlin 正式集成 | 部分（进程桥真机通过；AAR/JNI 未开始） | Spike 0/3 | Kotlin 稳定调用 DWS Go 核心 |
| DWS-M2 CredentialStore | 部分（DWS 使用 app 私有目录文件 DEK；Keystore 包裹 DEK 未实现） | DWS-M1 | Android Keystore 保护 DWS token/DEK |
| DWS-M3 SafeChat Android 可行性 | BLOCKED（Android 无可用原生库；当前 stub/fail-closed） | DWS-M1 | 确认企业加密正文能否解密 |
| DWS-M4 真实钉钉接入 | 部分（真实授权/会话列表/单聊历史已验证；实时连接建立，事件到达未验证） | DWS-M2 | 历史 + 实时分别真实验收 |
| DWS-M5 前台服务与生命周期 | 已实现（编译/单测/真机启停通过；锁屏/Doze/OEM/断网真机未验证） | DWS-M1/DWS-M4 | 可靠的 Android 实时运行环境 |
| DWS-M6 消息同步闭环 | 部分（后端消息/AI 候选/任务/记忆与 Android 闭环已实现；真实历史已上传；实时事件到达未验证） | DWS-M1–M5 | Android 采集 → 后端 → AI/任务/记忆 |

### DWS-M1：Go 与 Kotlin 正式集成

目标：验证 Kotlin 能否稳定调用 DWS Go 核心。

> 当前状态（2026-12-14）：进程桥（`nativeLibraryDir` + JSON-lines）已实现并真机验证 `Native DWS vdev/未登录`；已支持 `version/status/conversations/history/subscribe`，其中 `subscribe` 为 NDJSON 长连接。AAR/JNI 尚未开始；下一步是 NDK/gomobile + 最小 AAR。

工作：

1. 安装并配置 Android NDK。
2. 安装 gomobile。
3. 验证 Go 1.27 与 gomobile 兼容性。
4. 创建最小 Go API，例如 `ParseHello`。
5. 构建最小 AAR。
6. 在 Kotlin App 中调用 Go 方法。
7. 验证返回值、异常、线程与并发。
8. 验证 Go 侧取消、关闭和资源释放。
9. 评估 gomobile 不可行时的 c-shared + JNI 替代方案。

验收：Kotlin App 能在真实 Android 设备上调用 Go 方法，并通过基本生命周期与错误处理测试。

### DWS-M2：CredentialStore 正式适配

目标：让 DWS 认证体系使用 Android Keystore 保护的凭证存储。

工作：

1. 设计 Go `CredentialStore` 接口。
2. Kotlin 实现 Keystore 包装的加密存储。
3. 定义 Kotlin 与 Go 的凭证读写边界。
4. 验证 token 保存、读取、刷新和删除。
5. 验证进程重启后的恢复。
6. 验证退出登录和密钥失效场景。

验收：DWS 可在不接触明文持久化文件、不依赖 Windows DPAPI 的情况下使用 Android 凭证存储。

> 当前状态（2026-12-14）：DWS 进程使用 App 私有目录 `filesDir/dws/config|keychain` 下的文件 DEK；MindFlow JWT 使用 `TokenStore`（Android Keystore AES/GCM）。**Keystore 包裹 DWS DEK 仍未实现**，不能宣称 DWS token 已由 Keystore 保护。

### DWS-M3：SafeChat Android 可行性

目标：确认企业加密消息正文能否在 Android 上解密。

工作：

1. 调查 SafeChat 供应商是否提供 Android ABI 原生库。
2. 确认构建方式、ABI、许可证和分发授权。
3. 评估 JNI 调用方式。
4. 使用真实加密会话进行验证。
5. 若无法获得合法可用的 Android 原生库，维持 fail-closed，并明确产品支持边界。

验收：必须有真实解密测试证据，不能只凭源码或供应商口头描述宣布通过。

### DWS-M4：真实钉钉接入

历史消息与实时订阅必须分开验收。

历史消息：

- 真实授权账号认证。
- 指定群聊历史消息读取。
- 指定单聊历史消息读取。
- 分页、游标、去重。
- 增量续传。
- 不完整结果识别。
- 加密消息正文状态。

实时订阅：

- 真实 Stream 连接。
- 指定会话范围。
- 事件类型过滤。
- 断线重连。
- Token 过期刷新。
- 事件去重。
- 取消订阅。
- 进程重启恢复。

验收：真实钉钉授权账号下，两条链路分别有可复现的测试证据。

> 当前状态（2026-12-14）：组织管理员开启 CLI 访问管理后，真机官方设备流授权成功（`authenticated=true`）；真实会话列表 35 个、单聊历史同步 37 条并上传后端已验证；实时订阅连接与前台服务监听/停止已验证，但测试期间未发送群消息，事件到达入库未验证。SafeChat 仍未验证。

### DWS-M5：Android 前台服务与生命周期

目标：实现 Android 上可靠的实时订阅运行环境。

工作：

1. 实现前台服务。
2. 使用通知显示运行状态。
3. 支持启动、停止、重连。
4. 验证锁屏。
5. 验证 Doze。
6. 验证电池优化。
7. 验证 OEM 后台限制。
8. 验证网络切换。
9. 验证进程被杀后的恢复。

原则：

- WorkManager 用于历史补同步和上传重试。
- WorkManager 不负责维持持续 WebSocket。
- 实时连接由前台服务管理。
- Android 目标 API 对应的服务类型、权限和通知要求必须核实官方文档。

> 当前状态（2026-12-14）：`DwsStreamForegroundService`（`dataSync` 类型、`dws_stream` 通知渠道、启动/停止动作）已实现；ViewModel 通过 `startForegroundService` 启停；Android 编译与单测通过。**锁屏、Doze、电池优化、OEM 后台限制、网络切换、进程被杀恢复均未真机验证**；真实 Stream 仍因无授权 BLOCKED。

### DWS-M6：MindFlow 消息同步闭环

只有 DWS-M1–M5 的必要能力经过验证后，才进入这一阶段。

目标：Android 采集 → 本地持久化 → 安全上传 → Django 后端 → 消息分析 → 任务提取 → 长期记忆。

重点：

- Room 消息缓存。
- Outbox 上传队列。
- 消息去重。
- 断网恢复。
- 历史与实时消息统一数据契约。
- 后端幂等接收。
- 消息来源与设备信息。
- 附件元数据与下载策略。
- 加密消息部分可读状态。

不要在尚未确定真实采集能力前，提前将所有后端接口和业务逻辑锁死。

> 当前状态（2026-12-14）：Room/Outbox/去重/WorkManager 上传、后端幂等 ingest、同步记录、AI 消息理解（`process_external_messages`）、`message_insights` 候选、任务/记忆确认与 Android 候选 UI 已实现；后端 172 tests、Android 编译/单测通过。真实钉钉采集仍 BLOCKED，附件仅元数据，Mock 数据与真实数据/上传已隔离。
