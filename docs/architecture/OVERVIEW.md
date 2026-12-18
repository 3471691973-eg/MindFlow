# MindFlow 总体架构

> 状态：已设计（2026-12-14 DWS Android Runtime 桥实施校正）
> 适用范围：Android 客户端、Django 后端、外部平台接入、AI 调用。
> 相关文档：[平台接入](INTEGRATIONS.md) · [API 契约](../api/API_CONVENTIONS.md) · [数据库](../database/DATABASE.md) · [AI 规范](../ai/AI_GUIDELINES.md) · [ADR-0009](../decisions/0009-dws-as-dingtalk-collection-core.md)

---

## 1. 设计原则

1. **后端是唯一可信源**：消息、任务、记忆、对话的权威数据在 PostgreSQL；Android 只做缓存与离线队列。
2. **采集与理解分离**：采集层只负责“拿到原始信息”，AI 理解必须经过后端统一处理。
3. **平台适配器隔离**：第三方平台差异封装在适配器内，核心业务只依赖统一数据模型。
4. **契约先行**：Android 与后端通过 `/api/v1/` 契约协作，不共享业务代码。
5. **用户确认优先**：AI 产出的任务先进入建议状态，高风险动作不允许模型直接执行。
6. **诚实记录能力**：平台权限和限制必须实测记录，不以“接口存在”推断“功能可用”。
7. **MVP 优先**：不为了架构完整性引入当前用不到的服务、表或抽象。

### 1.1 运行环境与采集方向（2026-12-11 校正，ADR-0009）

- **最终采集运行环境是 Android 手机**：Android 负责 DWS 适配、本地缓存、去重与上传；后端负责标准化、持久化、AI 理解、长期记忆与任务提取。
- **DWS 是钉钉采集核心**：外部项目 [DWS](https://github.com/DingTalk-Real-AI/dingtalk-workspace-cli)（Go）提供历史消息读取、实时订阅、认证、分页去重与 SafeChat 解密（**源码能力；Android 当前为 stub**）；它是技术来源，不在 MindFlow 仓库内。
- **PC / Windows 是开发与 DWS 研究环境**：用于 Django、Gradle、本地 PostgreSQL / Qdrant / Embedding 服务与测试，不是最终产品采集入口。
- **通知监听 / 系统分享是补充**：只能读取通知文本或用户主动分享内容，不能读取应用内聊天历史；不能替代 DWS。
- **Android 迁移部分完成（2026-12-14）**：纯 Go CLI 编译/Android 真机、Keystore、App 内 Go 探针进程 IPC 已验证；后端消息 API、Android Room/Outbox/WorkManager、DWS 页面与真实 DWS Runtime 桥（Native DWS vdev/未登录）已实现并真机运行；Mock 上传已禁用。SafeChat Android ABI、JNI/gomobile、真实钉钉历史/实时、前台服务仍未验证。
- **采集范围与认证**：用户选择指定群聊/私聊；默认不采集全部聊天；只走 DWS 官方授权，token 用 Android Keystore 保存，不上传 MindFlow 后端。
- **加密消息**：Issue #1091 的场景必须重新实测；无法解密时明确标记，不伪造正文。

---

## 2. 逻辑架构

```mermaid
flowchart TB
  subgraph Android[Android 客户端]
    UI[Jetpack Compose UI]
    VM[ViewModel]
    Repo[Repository]
    Local[(Room cache<br/>outbox)]
    Collect[采集层<br/>DWS Android Adapter<br/>+ 通知/分享补充]
  end

  subgraph Backend[Django 后端]
    API[REST API /api/v1]
    Auth[认证与用户隔离]
    Ingest[消息入库与去重]
    AISvc[AI 编排服务]
    TaskSvc[任务服务]
    MemSvc[记忆服务]
    Adapter[平台适配器]
    Worker[Celery Worker]
  end

  subgraph Data[数据层]
    PG[(PostgreSQL 16)]
    Redis[(Redis 7<br/>cache + broker)]
  end

  subgraph Ext[外部]
    DS[DeepSeek API]
    Platforms[DWS / 钉钉 / 飞书]
  end

  UI --> VM --> Repo
  Repo --> Local
  Repo -->|HTTPS| API
  Collect --> Local
  API --> Auth --> Ingest
  Ingest --> PG
  Ingest -. 异步任务名 .-> Worker
  Worker --> AISvc
  AISvc --> DS
  AISvc --> PG
  AISvc --> TaskSvc
  TaskSvc --> PG
  MemSvc --> PG
  API --> TaskSvc
  API --> MemSvc
  Platforms -->|Webhook| Adapter --> Ingest
  Adapter --> Platforms
  API --> Redis
  Worker --> Redis
```

---

## 3. 部署架构

```mermaid
flowchart LR
  subgraph UserSide[用户侧]
    Phone[Android 真机]
    OtherApps[钉钉 / 飞书等 App]
  end

  subgraph Server[Linux 云服务器]
    Nginx[Nginx + TLS]
    Web[Gunicorn + Django]
    Celery[Celery Worker]
    PG[(PostgreSQL 16)]
    Redis[(Redis 7)]
  end

  subgraph Cloud[外部云服务]
    DeepSeek[DeepSeek API]
    DingTalk[钉钉开放平台]
    Feishu[飞书开放平台]
  end

  OtherApps -->|系统通知（补充）| Phone
  Phone -->|DWS：HTTPS + WSS| DingTalk
  Phone -->|HTTPS /api/v1| Nginx
  Nginx --> Web
  Web --> PG
  Web --> Redis
  Celery --> Redis
  Celery --> PG
  Web --> DeepSeek
  Celery --> DeepSeek
  Feishu -.->|未来平台 Webhook| Nginx
  Web -.-> Feishu
```

- 开发环境：Windows / macOS / Linux 均可（后端本地运行，Android 模拟器/真机）。**Windows 只是开发工具链与 DWS 研究环境，不是最终产品采集入口。**
- 采集运行环境：Android 手机。DWS 核心在 Android 侧运行；PC / Windows 不承担最终产品采集。
- 部署环境：Linux 云服务器，Nginx 终止 TLS，Gunicorn 运行 Django，systemd 管理，Celery 独立进程。
- MVP 使用单机部署；数据库与 Redis 可与应用同机，但必须配置备份与访问限制。
- 生产环境必须是 HTTPS。Android 正式包禁止明文 HTTP。

---

## 4. Android 与后端职责边界

| 能力 | Android | 后端 |
| --- | --- | --- |
| 认证 | 保存 MindFlow access/refresh；DWS 钉钉 token 存 Android Keystore | 签发 MindFlow JWT；**不接收钉钉 token** |
| DWS 采集 | DWS Android Adapter 调用外部 DWS 核心：历史消息 + 实时订阅 | 接收、校验、去重、入库、AI 分析 |
| 采集范围 | 用户选择指定群聊/私聊；允许列表/游标保存在客户端 | 只处理已上报条目；不推断、不补全未采集消息 |
| 通知/分享（补充） | NotificationListenerService / `ACTION_SEND`，仅作 DWS 不可用时的补充 | 接收、入库、触发分析 |
| 消息中心 | 展示缓存、分页、筛选 | 权威数据、同步、AI 状态 |
| AI 对话 | 展示消息、发送输入、状态管理 | 组装上下文、调用 DeepSeek、存历史、计费 |
| 任务 | 列表、创建、编辑、确认、完成 | 状态机、权限、AI 提取、校验 |
| 记忆 | 查看、编辑、删除 | 存储、去重、隔离、检索 |
| 平台接入 | DWS Android Adapter 负责钉钉侧；不持有平台 Secret | 不接收钉钉 token；只处理 MindFlow 数据与 AI |
| 密钥 | 保存 MindFlow token 与 DWS 本地凭证（Android Keystore） | 保存 DeepSeek Key；**不保存钉钉 token** |
| 离线 | outbox + Room 缓存 | 不假设客户端在线 |

**硬边界：**

- Android 不直接请求 DeepSeek，不包含任何模型供应商密钥。
- Android 不直接请求钉钉/飞书 OpenAPI（未来 OAuth 授权页除外，授权码交给后端换取 token）。
- 后端不信任客户端上报的 `user_id`、时间、来源真实性；一律由认证态和适配器确定。
- 平台原始 JSON 不直接透传给移动端；由后端转换为契约模型。

---

## 5. 核心流程

### 5.1 消息采集 → AI 理解 → 任务建议

```mermaid
sequenceDiagram
  autonumber
  participant OS as Android 系统
  participant App as MindFlow App
  participant DWS as DWS 核心
  participant WM as WorkManager
  participant API as Django API
  participant Q as Redis / Celery
  participant LLM as DeepSeek
  participant DB as PostgreSQL
  participant User as 用户

  App->>DWS: 用户授权后拉取指定会话历史 / 订阅实时事件
  DWS-->>App: 历史消息 / 实时事件（NDJSON）
  App->>App: 解析、脱敏、生成去重键
  App->>App: 写入 Room outbox
  WM->>API: POST /messages/ingest（批量）
  API->>DB: 按 client_message_id / external_id 幂等入库
  API-->>WM: 逐条 created / duplicate / rejected
  API-->>Q: 发布 analyze_message(message_id)
  Q->>LLM: 结构化任务提取
  LLM-->>Q: JSON（任务候选）
  Q->>DB: 校验后写 tasks(status=suggested)
  Q->>DB: 更新 message.ai_status=processed
  User->>API: GET /tasks?status=suggested
  User->>API: POST /tasks/{id}/confirm
  API->>DB: status=todo
```

关键规则：

- 采集失败不阻塞用户使用；消息先落本地 outbox，网络恢复后重试。
- 入库成功即返回，AI 分析异步执行；AI 失败不丢消息，`ai_status=failed` 可重试。
- 同一通知重复上报不产生重复消息。
- AI 任务默认 `suggested`，确认后才进入 `todo`。
- 采集范围由用户选择：指定群聊/私聊；默认不采集全部聊天；DWS 历史读取与实时订阅分别验收。
- 通知监听/系统分享只作补充，**不读取应用内聊天历史**；不能替代 DWS。
- 钉钉 token 只存 Android Keystore，不上传 MindFlow 后端；不复制 Windows DPAPI 凭证。
- 加密消息（Issue #1091）无法解密时返回明确状态并标记 `partial`，不伪造正文。
- 不得使用无障碍自动化、Hook、Root、破解协议等非官方手段补全消息。

### 5.2 AI 对话

```mermaid
sequenceDiagram
  autonumber
  participant App as Android
  participant API as Django API
  participant DB as PostgreSQL
  participant LLM as DeepSeek

  App->>API: POST /ai/conversations/{id}/messages
  API->>DB: 校验会话归属，保存 user message
  API->>DB: 读取最近历史 + 相关记忆
  API->>LLM: chat completion（系统提示 + 上下文）
  LLM-->>API: 文本 + usage
  API->>DB: 保存 assistant message + ai_usage_logs
  API-->>App: 201 {user_message, assistant_message, conversation}
```

MVP 采用**同步请求**（服务端等待模型返回），客户端超时 75 秒。流式输出（SSE）列入 P1，见 [路线图](../MVP_ROADMAP.md)。

上下文规则：

- 客户端只发送新消息，历史由后端维护，避免客户端篡改上下文。
- 记忆注入有数量与 token 上限；不注入未授权用户的任何数据。
- 模型输出不直接执行任何写操作。

### 5.3 平台消息接入（钉钉 / 飞书）

```mermaid
sequenceDiagram
  autonumber
  participant P as 钉钉/飞书
  participant N as Nginx
  participant API as Django API
  participant Ad as Platform Adapter
  participant Svc as Message Service
  participant DB as PostgreSQL

  P->>N: Webhook / Event（签名）
  N->>API: 转发请求
  API->>Ad: 验签、解析、规范化
  Ad->>Svc: NormalizedMessage
  Svc->>DB: 去重 + 入库
  Svc-->>API: 结果
  API-->>P: 200（平台要求的确认格式）
```

限制（详见 [INTEGRATIONS.md](INTEGRATIONS.md)）：

- 机器人通常只能接收其所在会话/被 @ 的消息，**不能读取用户私人聊天全量记录**。
- 企业合规存档、会话内容存档等能力需要企业管理员授权和额外审批，不能假设可用。
- 具体事件名、权限 scope、包名必须按目标企业实际验证并记录。

### 5.4 任务提取与任务创建

1. 用户手动触发，或消息入库后异步触发。
2. 后端读取消息内容（不可信输入），按 Prompt 模板请求 DeepSeek，要求 JSON。
3. 用 Pydantic/Serializer 校验：标题长度、优先级枚举、截止时间格式、来源消息归属。
4. 校验失败 → 重试一次（带错误反馈）→ 仍失败则记录 `AI_OUTPUT_INVALID`，不创建任务。
5. 通过校验 → 创建 `tasks`，`status=suggested`、`ai_generated=true`、`confidence`。
6. 用户在 App 确认 → `todo`；拒绝 → `cancelled`。
7. 任何情况下，AI 不得直接删除任务、发送消息或调用外部写接口。

### 5.5 长期记忆

采用三层记忆：常驻 Profile、结构化 MemoryEntry、原始 Conversation/Message。自动记忆负责把对话转成结构化事实；Dreaming 负责增量整理；Qdrant 只做语义召回，PostgreSQL 是唯一事实源。

```mermaid
flowchart LR
  Msg[Conversation / Message] --> Ext[提取 Worker]
  Ext --> Conf[确定性置信度]
  Conf -->|>=0.85| Rel[关系判定]
  Conf -->|0.60-0.85| Cand[memory_candidates]
  Conf -->|<0.60| Drop[丢弃]
  Rel -->|add/supplement/update| Mem[memory_entries]
  Rel -->|conflict/pending| Cand
  Cand -->|用户确认| Mem
  Dream[Dreaming] -->|增量 + 幂等操作| Mem
  Mem --> Profile[memory_profiles]
  Mem --> Outbox[memory_vector_docs]
  Outbox -->|Worker| Qdrant[(Qdrant)]
  Profile --> Context[对话上下文]
  Mem -->|关键词/bigram| Context
  Qdrant -->|语义召回 + 回查 PG| Context
```

- Profile 由 active、未过期、未逻辑删除、未 `never_mention` 的条目生成，≤1200 字符；客户端只读。
- 分类固定 8 种；状态 active/archived/superseded/expired；逻辑删除用 `deleted_at`。
- 自动写入：服务端计算 confidence，不信任模型自报值；高置信度直接写，中置信度进候选，低置信度丢弃。
- 关系：add/supplement（保留旧条目）/update（旧条目 superseded）/conflict/pending/noop；不确定不覆盖。
- Dreaming：游标增量、每用户单运行、失败不推进游标、操作幂等；单用户失败不影响他人。
- 检索：关键词/bigram + Qdrant 向量召回 + RRF 合并；向量不可用自动降级；所有命中回查 PostgreSQL。
- 去重：规范化 hash + 关键词/近似；冲突返回 409，保留 superseded/conflict 扩展位。
- 用户可归档、逻辑删除、设置 never_mention、关闭记忆；原话与派生记忆分开处理。
- 敏感信息第一层检测；检测异常时自动写入 fail-closed；不自动推断健康、宗教、政治、性取向等敏感属性。

---

## 6. 模块依赖规则（后端）

```mermaid
flowchart TD
  common[apps.common]
  users[apps.users]
  external_messages[apps.external_messages]
  tasks[apps.tasks]
  memory[apps.memory]
  ai[apps.ai]
  integrations[apps.integrations]

  users --> common
  external_messages --> common
  external_messages --> users
  tasks --> common
  tasks --> users
  memory --> common
  memory --> users
  ai --> common
  ai --> users
  ai --> external_messages
  ai --> tasks
  ai --> memory
  integrations --> common
  integrations --> users
  integrations --> external_messages

  external_messages -.->|Celery 任务名，运行时解耦| ai
  tasks -.->|数据库外键 source_message_id| external_messages
```

规则：

- `common` 不依赖任何业务 app。
- 消息域的后端 app 名为 `apps.external_messages`（避免与 `django.contrib.messages` 标签冲突）；对外 API 路径仍是 `/messages`。
- 领域 app 之间优先单向依赖；跨域异步协作通过 Celery 任务名发布（`apps/common/celery_names.py`），避免 `external_messages` import `ai` 造成循环。
- `tasks` 通过字符串外键引用消息，不 import `external_messages` 的代码。
- `integrations` 调用 `external_messages` 的入库服务；`external_messages` 不 import `integrations`。
- **DWS 不在这张后端模块图内**：Android `collector/dws/` 通过 `/messages/ingest` 进入 `external_messages`；后端 `integrations` 仅为未来飞书/Webhook 预留，不承载 DWS 或钉钉 token。
- `ai` 可以读取消息、检索记忆、创建建议任务；`memory` 可以读取 `ai` 的 Conversation/Message 作为事实来源（模型外键 + 函数内 import），但不得在模块顶层反向 import `ai.services`。
- `memory` 由后台 Worker（management command）驱动，不依赖 Celery；新增的 Dreaming/Operations/Vector Sync 均复用 DB 任务表 + `SELECT ... FOR UPDATE SKIP LOCKED`。
- `external_messages` 不直接依赖 `ai` 的代码。
- 共享工具放 `common`，但不得变成“什么都往里塞”的垃圾桶。

---

## 7. 数据、缓存与异步任务

| 组件 | 角色 | 规则 |
| --- | --- | --- |
| PostgreSQL 16 | 权威数据 | 所有业务数据；事务边界；唯一约束去重 |
| Redis 7 db 1 | 缓存 | 只缓存可重建数据（用户信息、列表页、限流计数）；不存唯一业务事实 |
| Redis 7 db 0 | Celery broker | 任务队列；不与应用缓存混用 |
| Celery Worker | 异步执行 | AI 分析、平台同步、批量处理；任务幂等、可重试 |
| Room | Android 本地缓存 | 消息、任务、outbox；以服务端数据为准 |

异步任务约束：

- 任务只传 ID 或最小必要数据，不传大对象、不传凭证。
- 任务必须幂等：重复执行不产生重复消息/任务/记忆。
- 失败重试有上限（默认 3 次，指数退避），超过后记录失败状态。
- 不在数据库事务中调用 LLM 或外部 HTTP。
- 单个任务设置超时（AI 120 秒），避免 worker 被占死。

---

## 8. 失败与降级

| 故障 | 行为 | 用户可见结果 |
| --- | --- | --- |
| Android 离线 | 写 outbox，WorkManager 重试 | 消息中心可用缓存；上传稍后完成 |
| 后端不可用 | 客户端指数退避，不无限重试 | 显示“服务暂不可用” |
| DeepSeek 超时/限流 | 重试 2 次，仍失败记录错误 | 消息保存成功，AI 状态 `failed`，可稍后重试 |
| AI 输出非法 JSON | 带错误反馈重试 1 次 | 不创建任务，提示“未能提取” |
| 平台 Webhook 验签失败 | 拒绝并记录（不含正文） | 平台侧收到 4xx |
| 平台 token 过期 | 标记连接 `expired`，通知用户重连 | 同步暂停，不影响本地采集 |
| Redis 不可用 | API 仍可读写数据库；异步任务积压 | AI 分析延迟，消息入库不受影响 |
| 数据库不可用 | 返回 503，不降级到本地文件 | 明确的服务不可用 |

---

## 9. 安全与隐私（架构级）

- 全链路 HTTPS；Android 正式包禁止明文。
- 用户数据按 `user_id` 隔离，所有查询从认证用户出发。
- 平台凭证与 DeepSeek Key 只存在服务端；平台凭证应用层加密。
- 日志不记录消息正文、Token、密码、Secret。
- AI 上下文最小化：只发送完成任务所需的内容。
- 用户可删除消息、任务、记忆和账号；删除策略见 [数据库文档](../database/DATABASE.md)。

详细要求见 [安全规范](../security/SECURITY.md)。

---

## 10. 非目标（当前阶段）

以下内容明确不在第一阶段：

- iOS 客户端、Web 管理后台。
- 以 PC / Windows 作为最终产品采集入口（DWS 研究可用，但产品入口是 Android）。
- 用 Android 通知监听替代 DWS，或把通知监听描述为完整聊天记录读取。
- 通过无障碍自动化、Hook、Root、破解协议等非官方手段读取钉钉消息。
- 全量读取个人微信/钉钉/飞书私人聊天记录。
- AI 自动执行发送消息、支付、删除等高风险操作。
- 多租户企业级权限体系、组织架构同步。
- 复杂 RAG、多模型路由、跨用户共享记忆。
- 第三方 Embedding API（用户记忆正文只允许本地 Embedding 服务）。
- 实时协同、多设备同步冲突合并。
- 自建模型推理。

这些不是永远不做，而是**不在 MVP 承诺范围内**。

---

## M7 AI 信息理解与上下文分析（2026-12-15 实现）

```text
Android DWS 采集 -> Room/Outbox/WorkManager -> POST /api/v1/messages/ingest
  -> external_messages 持久化 + ConversationContext 标记待分析 + AnalysisRun(pending)（不调用 LLM）
  -> 管理命令 process_analysis_runs（DB-backed durable worker，可重启恢复/退避重试）
       -> G1 预处理/过滤/重要性预筛选/会话上下文窗口（增量、版本、Token 预算）
       -> G2 混合检索（PostgreSQL 关键词 + 既有记忆 hybrid retrieval；项目/任务/历史消息）
       -> G3 DeepSeek 结构化输出（5 个版本化 Prompt）+ 严格 Schema/证据/时间/置信度校验
       -> G4 项目建议关联、任务去重/更新/完成/取消候选、EvidenceReference、用户反馈与忽略抑制
       -> MemoryCandidate（复用长期记忆候选/敏感检测/去重）
  -> Android 智能工作台（Overview / 洞察 / 任务候选 / 项目动态 / 证据 / 分析状态 / 确认·修改·忽略）
  -> 采纳任务候选 -> 正式 Task（项目/负责人/时间精度）-> 任务列表（后端任务）
```

约束：所有查询按当前用户隔离；跨用户返回 404；消息原文不被 AI 预处理覆盖；采集与 AI 分析解耦；异步分析使用 PostgreSQL 持久化队列（未引入 Celery/新依赖）；`projects` 为最小模型，AI 只建议不篡改项目；阶段状态见 [M7 实施报告](../integrations/M7_AI_CONTEXT_INTELLIGENCE_IMPLEMENTATION_REPORT.md)。

---

## M8 高自主个人 Agent（2026-12-15 实现）

```text
Android Agent Center（首页/新目标/Plan Viewer/Run 详情/Approval Center/Tool Permissions/Settings/Kill Switch）
  -> Django /api/v1/agent/*（认证 + owner 隔离 + 幂等）
       -> AgentJob DB 队列（lease/heartbeat/recover） -> run_agent_worker
            -> Context Builder（项目/任务/M7.3 授权消息/既有 Memory；未授权消息过滤）
            -> Planner/Replanner（DeepSeek JSON mode；仅已授权工具） + Plan Validator
            -> Policy Engine（默认拒绝 + Grant 范围/风险/审批绑定） -> Approval Service
            -> Tool Registry/Executor（25 内置工具：project/task/document/workspace/test白名单/git只读）
            -> Observation（success_criteria） -> 重试/重规划/取消/暂停/恢复/预算/deadline
            -> AgentEvent 有序审计 + ToolExecution 脱敏记录 + 完成写入简洁 Memory 经验
```

约束：消息授权与工具执行授权完全分离；未授权工具默认拒绝；模型输出永不直接执行（必须过 Validator/Policy/审批/预算/幂等）；固定 argv 子进程隔离（非容器沙箱）；真实钉钉 E2E 仍 BLOCKED；开发库未迁移。详见 [M8 架构](../agent/M8_ARCHITECTURE.md)、[安全模型](../agent/M8_SECURITY_MODEL.md)、[最终验收报告](../agent/M8_5_FINAL_ACCEPTANCE_REPORT.md)。
