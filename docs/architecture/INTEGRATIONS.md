# 外部平台接入设计

> 状态：已设计（2026-12-11 Android-first 校正）；**平台能力全部为待验证**（截至 2026-12-11 未做真实账号联调）
> 相关：[总体架构](OVERVIEW.md) · [安全规范](../security/SECURITY.md) · [API 契约](../api/API_CONVENTIONS.md) · [ADR-0008](../decisions/0008-android-first-message-collection.md)

---

## 1. 基本原则

1. **适配器隔离**：每个平台一个适配器，输出统一的 `NormalizedMessage`。核心业务不得出现平台专有字段判断。
2. **能力诚实**：只写已验证的能力；未验证的标注“待验证”，并记录验证条件。
3. **最小权限**：只申请完成当前功能所需的最小 scope；宁可不做，不多要权限。
4. **凭证不出后端**：平台 Secret、access token 只存后端，应用层加密；日志和 API 响应永不回显。
5. **Webhook 必验签**：验签、防重放、限制时间窗；失败的请求不进入业务逻辑。
6. **失败可观测**：同步记录保存状态、错误码、时间；不静默吞错。

### 1.1 运行环境与方向校正（2026-12-11）

**审计事实**：

- 本仓库**不存在** PC / Windows 钉钉消息读取实现。`backend/apps/integrations/`、`backend/apps/external_messages/`、`backend/apps/tasks/` 均只有 `apps.py`；全仓库没有 Windows API、DLL、`pywin32`、`uiautomation`、桌面客户端 Hook 或钉钉本地数据库读取代码。
- Android 目前也只有骨架：没有 `NotificationListenerService`、没有 `collector/` 包、没有 WorkManager 依赖，Manifest 仅声明 `INTERNET`。
- 文档中的钉钉 OpenAPI / DWS / Webhook 均为**设计假设或待验证项**，不是既有实现。

**方向**：

1. 消息采集以 **Android 手机**为运行环境；PC / Windows 仅用于开发与本地基础设施。
2. 不假设存在可迁移的 PC 读取器；若未来在仓库外发现相关实现，先单独审计，不得直接宣称可移植。
3. Android 采集只使用官方、用户可见、可撤销的能力：通知监听、系统分享；官方 SDK / 开放平台接口须先验证。
4. 采集范围由用户选择；默认不采集第三方应用；通知监听不是完整聊天记录。
5. 现有 `/api/v1/` 契约保持稳定；缺口字段先记录，不静默新增。

---

## 2. 能力矩阵（必须实测后更新）

> 下表是**待验证假设**，不是承诺。任何“支持/不支持”的结论都必须附验证记录。
> 验证记录模板见第 7 节。

| 能力 | Android 通知监听 | Android 系统分享 | 钉钉 | 飞书 |
| --- | --- | --- | --- | --- |
| 触发方式 | 系统通知到达 | 用户主动分享 | 机器人事件 / OpenAPI / DWS（待验证） | 事件订阅 / OpenAPI |
| 能拿到用户私人聊天全量 | 否 | 否 | **待验证（通常否）** | **待验证（通常否）** |
| 能由用户选择指定群聊/私聊 | **部分**：只能按通知中的会话标题/包名过滤；未通知或历史消息不可得 | 否（用户逐次分享） | 待验证（取决于权限/机器人所在会话） | 待验证 |
| 能拿到机器人所在群消息 | 否（只看通知摘要） | 否 | 待验证 | 待验证 |
| 能拿到 @机器人 的消息 | 否 | 否 | 待验证 | 待验证 |
| 历史消息回溯 | 否 | 否 | 待验证（可能受企业存档能力限制） | 待验证（受权限限制） |
| 需要企业管理员审批 | 否 | 否 | 视应用类型 | 视应用类型 |
| 需要用户授予系统权限 | 是（通知使用权） | 否（每次分享） | 否 | 否 |
| 内容完整性 | 可能被截断/折叠 | 用户选择的内容 | 取决于 API | 取决于 API |
| 离线可用 | 是（本地先存） | 是（本地预览） | 否 | 否 |

已知事实（不依赖平台 API）：

- Android `NotificationListenerService` 只能读取**通知**，不能读取应用内聊天历史；通知内容可能被系统或应用折叠、截断，用户也可能关闭通知。
- Android Sharesheet 只能处理用户**主动分享**的内容，不能后台抓取。
- 因此，**Android 本地采集是 MVP 最可靠的信息入口**；平台 OpenAPI 是增强，不是前置条件。

### 2.1 采集范围与用户授权模型

产品要求支持“用户选择指定群聊、指定私聊，不默认采集所有聊天”。在 Android 通知监听路径下，必须区分**访问能力**与**过滤策略**：

| 层级 | 能做到 | 不能做到 |
| --- | --- | --- |
| 来源包允许列表 | 用户选择启用哪些应用（如钉钉、飞书）；默认关闭 | 不能读取未产生通知的消息 |
| 会话过滤 | 按通知标题/发送者/会话名匹配用户配置的群聊或私聊关键词 | 不能读取被用户关闭通知、被系统折叠或应用未发出的消息 |
| 内容范围 | 只处理通知中实际出现的标题/正文/大文本 | 不能补全应用内历史、撤回消息或未通知内容 |
| 授权撤销 | 用户可随时关闭监听、删除本地缓存、停止上传 | 已上传数据需通过删除接口单独清理 |

实现约束：

1. 允许列表保存在 Android 本地（DataStore/Room），默认空；不得在服务端默认开启任何来源。
2. 过滤发生在写入 outbox 之前；未命中允许列表的通知直接丢弃，不产生上传请求。
3. 服务端只接收已经过用户授权的条目；不提供“按用户拉取全量消息”的接口。
4. 不得用无障碍服务、Hook、Root 或破解协议绕过钉钉权限；官方 Android SDK / 开放平台接口须先验证。
5. 产品文案必须写明：通知监听只能采集通知文本，可能不完整；用户选择范围不等于保证采集到该会话的全部消息。

### 关于钉钉 DWS

**本仓库没有 DWS 实现，也不确认其运行环境（可能是桌面 / CLI 工具）。** 不得假设它能在 Android 运行，或能从 PC 直接移植；在官方文档与实际测试完成前，只能作为研究项，不能作为采集方案。

需要先验证 Dingtalk Workspace CLI（DWS）的以下事项：

- 获取渠道、许可证、部署环境与版本要求。
- 认证/授权模型：个人账号、企业应用、管理员授权分别能做什么。
- 能力边界：能否读取目标会话消息、历史消息、@ 消息，还是只能发送/管理。
- 回调/事件机制、速率限制、数据保留与合规要求。
- 与官方开放平台（机器人、事件订阅、企业内部应用）的能力差异。

在验证完成前：

- 不得在文档、Demo 或对用户的说明中使用“DWS 已接入/支持读取消息”的表述。
- 若 DWS 不可用或不满足需求，退回官方开放平台能力，并如实记录限制。

### 关于飞书

- 优先使用官方 OpenAPI + 事件订阅。
- 事件名、权限 scope、机器人可加入的会话类型、历史消息读取能力，以飞书开放平台控制台和目标企业的实际配置为准。
- 常见限制：机器人只能接收其所在会话中触发的消息事件；读取历史消息通常需要额外权限或企业级能力。**具体以实测为准。**

### 常见包名（需实测确认）

| 应用 | 包名（待确认） |
| --- | --- |
| 钉钉 | `com.alibaba.android.rimet` |
| 飞书 | `com.ss.android.lark` |

包名可能随版本/渠道变化，必须在目标真机上验证；不得硬编码为唯一判断依据，应允许用户手动配置。

---

## 3. 适配器架构

### 3.1 统一接口

后端：`backend/apps/integrations/`

```
apps/integrations/
├── base.py                 # PlatformAdapter 协议、NormalizedMessage
├── dingtalk/
│   ├── adapter.py          # 实现 PlatformAdapter
│   ├── client.py           # OpenAPI/DWS 调用封装
│   ├── auth.py             # token 获取与刷新
│   └── webhook.py          # 验签与事件解析
├── feishu/
│   ├── adapter.py
│   ├── client.py
│   ├── auth.py
│   └── webhook.py
└── api/                    # 连接管理、同步触发、webhook 入口
```

`PlatformAdapter` 至少包含：

```python
class PlatformAdapter(Protocol):
    platform: str

    def verify_connection(self, connection) -> ConnectionStatus: ...
    def fetch_incremental(self, connection, cursor) -> FetchResult: ...
    def parse_webhook(self, request) -> list[NormalizedMessage]: ...
    def normalize(self, raw: dict) -> NormalizedMessage: ...
```

`NormalizedMessage`（与消息入库服务共享）：

```text
source: dingtalk | feishu
external_id: 平台消息唯一 ID（缺失时由适配器生成稳定哈希）
sender_name / sender_id
conversation_id / conversation_title
content / content_type
received_at（UTC）
metadata（平台原始字段，白名单）
```

### 3.2 Android 采集层

`android/.../collector/notification/` 与 `collector/share/` 产出与契约一致的 `ingest` 条目：

- `source`：`android_notification` / `android_share`
- `external_id`：`<source>:<package>:<stable_hash>`
- `client_message_id`：客户端 UUID，用于幂等
- 不把原始 `Bundle` 全量上传；只保留白名单字段。
- 钉钉相关解析与范围过滤可放在 `collector/dingtalk/`（或 `collector/notification/dingtalk/`），复用同一 outbox 与上传通道，不新建第二套网络栈。
- 允许列表（来源包、群聊、私聊、会话标题）在写入 outbox **之前**过滤；默认关闭。
- 当前 Android 代码尚未实现上述 collector；这里是设计约束，不是既有功能。

### 3.3 凭证管理

- Android 不保存钉钉/飞书 Secret。
- 后端 `platform_connections.credentials_encrypted` 使用 Fernet（`FIELD_ENCRYPTION_KEY`）加密。
- 支持密钥轮换：`FIELD_ENCRYPTION_KEY_PREVIOUS` 用于解密旧数据，再重新加密。
- 响应中永不返回 Secret；只返回连接状态、账号显示名、最近验证时间。
- 日志中禁止打印凭证、token、签名原文。

---

## 4. 接入流程

### 4.1 钉钉（目标流程，待验证）

```mermaid
sequenceDiagram
  participant User as 用户
  participant App as Android
  participant API as Django
  participant DT as 钉钉
  participant DB as PostgreSQL

  User->>App: 在设置页添加钉钉连接
  App->>API: POST /integrations/connections
  API->>DB: 加密保存凭证，状态 pending
  API->>DT: 获取/校验 token（具体方式待验证）
  DT-->>API: 成功/失败
  API->>DB: 状态 active/error
  API-->>App: 连接状态（不含凭证）
  DT->>API: Webhook 事件（验签）
  API->>DB: 规范化入库 + 异步分析
```

前置条件：

- 明确应用类型（企业内部应用/机器人/第三方应用）与可用 API。
- 企业管理员授权、IP 白名单、回调地址备案（如平台要求）。
- 确认是否支持目标会话类型、是否能读取历史、速率限制。

### 4.2 飞书（目标流程，待验证）

与钉钉一致，差异在：

- 使用飞书事件订阅（回调 URL、Verification Token / Encrypt Key）。
- 机器人需被加入目标会话；事件范围由应用权限决定。
- token 获取与刷新策略以官方文档为准。

### 4.3 同步策略

- **推送优先**：平台事件实时入库。
- **兜底拉取**：`POST /messages/sync` 触发增量同步（P1），记录 `sync_records.cursor`。
- 增量游标由适配器解释，核心业务不感知平台游标格式。
- 全量回溯不在 MVP；如支持，必须分页、限速、记录进度。

---

## 5. 消息规范化与去重

| 字段 | Android 通知 | Android 分享 | 钉钉/飞书 |
| --- | --- | --- | --- |
| `external_id` | 包名 + 通知 key/hash | 客户端 UUID | 平台消息 ID；缺失则稳定哈希 |
| `client_message_id` | 客户端 UUID | 客户端 UUID | 不使用 |
| `conversation_title` | 通知标题/会话名（可得时） | 无 | 平台会话名/ID |
| `content` | title/text/bigText 合并，限长 | 分享文本 | 平台文本/富文本纯文本化 |
| `metadata` | 包名、通知 ID 等白名单 | 来源应用、MIME | 平台事件类型、原始 ID 等白名单 |

去重：

1. 优先 `(source_id, external_id)` 唯一约束。
2. 客户端重试按 `(user_id, client_message_id)` 幂等。
3. 无 external_id 时使用 `dedup_hash`（规范化内容 + 发送者 + 时间窗）辅助判重。
4. 命中重复时返回已有记录，不报错、不重复触发 AI。

### 5.1 统一消息事件字段映射

产品层希望保留一组统一字段。**现有后端契约不得因本次方向校正而修改**；下表只做映射与缺口记录：

| 统一字段 | 现有契约 / 模型字段 | 状态 |
| --- | --- | --- |
| `platform` | `source`（`android_notification` / `android_share` / `dingtalk` / `feishu`）；平台来源另有 `message_sources.kind`、`platform_connections.platform` | 已有；注意“采集通道”与“平台”语义不同 |
| `conversation_id` | `external_messages.conversation_id` | 已有；MVP 通知/分享可能为空 |
| `conversation_type` | — | **缺口**：当前契约无群聊/私聊字段；需契约 + 迁移后才能落库 |
| `message_id` | `external_id`（平台/采集端稳定 ID） | 已有 |
| `sender_id` | `external_messages.sender_id` | 已有；通知路径通常拿不到 |
| `sender_name` | `external_messages.sender_name` | 已有 |
| `content_type` | `external_messages.content_type`（MVP 仅 `text`） | 已有 |
| `content` | `external_messages.content`（1–20000 字符） | 已有 |
| `timestamp` | `external_messages.received_at`（UTC RFC 3339） | 已有 |
| `attachments` | — | **缺口**：MVP 仅文本；附件需要对象存储与契约扩展 |
| `source_device` | —（可临时放入 `metadata` 白名单） | **缺口**；metadata 只作非权威辅助信息 |
| `sync_status` | 客户端 outbox 本地状态；服务端有 `ai_status` | **语义不同**，不可混用；客户端状态不上传为业务字段 |

规则：

- 缺口字段（`conversation_type`、`attachments`、`source_device`）必须先更新 [API 契约](../api/API_CONVENTIONS.md) 与 [数据库文档](../database/DATABASE.md)，再走 migration 与双端 DTO；不得在代码里静默添加。
- `source_device` 可作为 `metadata` 白名单字段临时使用，但不得作为权限或去重依据。
- 客户端 outbox 的 `PENDING/UPLOADING/UPLOADED/FAILED` 是本地状态，不等同于服务端 `ai_status`。

---

## 6. 安全与合规

- Webhook 验签：签名、时间戳、随机数；拒绝过期请求（建议 5 分钟窗口）。
- 回调接口只接受平台来源；必要时限制 IP（平台 IP 段会变化，不能作为唯一手段）。
- 平台 token 过期：标记连接 `expired`，暂停同步，提示用户重新授权。
- 企业数据：遵守企业管理员授权范围；不跨会话、不跨用户读取。
- 个人信息保护：采集内容用于用户本人服务；提供删除能力；AI 传输最小化。
- 平台条款：确认是否允许将消息内容传给第三方模型（DeepSeek）。**这是上线前必须确认的合规项。**
- 用户可见的隐私说明必须写明：采集哪些数据、存多久、发送给谁（模型供应商）、如何删除。

---

## 7. 验证记录（必填）

每次平台验证后，在对应模块文档追加记录，禁止只写在聊天里。

```markdown
### 验证记录：<平台> / <能力>

- 日期：YYYY-MM-DD
- 平台与应用类型：
- 账号/企业类型：
- 权限 scope / 事件名：
- 调用方式（Webhook / 主动拉取 / DWS）：
- 实际结果：
- 限制与异常：
- 证据位置（截图/日志路径，是否含敏感信息已脱敏）：
- 结论：支持 / 部分支持 / 不支持 / 待继续验证
- 对产品的影响：
```

验证结论必须区分：

- 官方文档声称支持；
- 沙箱/测试企业验证通过；
- 真实企业账号验证通过；
- 生产可持续使用（含限额、稳定性、审批）。

---

## 8. 错误处理

| 场景 | 处理 |
| --- | --- |
| 验签失败 | 返回 401/403，记录事件类型，不记录正文 |
| 凭证无效 | 连接状态 `error`，错误码 `PLATFORM_AUTH_FAILED` |
| token 过期 | 尝试刷新；失败则 `expired`，暂停同步 |
| 平台限流 | 指数退避；同步记录 `partial`，保留游标 |
| 事件重复 | 按 external_id 去重，返回成功 |
| 未知事件类型 | 记录并忽略，不影响其他事件 |
| 适配器解析异常 | 记录 `PLATFORM_PARSE_ERROR`，不写入半成品数据 |

---

## 9. 当前结论

- **消息采集运行环境是 Android 手机**；PC / Windows 仅用于开发，仓库内不存在可迁移的 PC 钉钉读取实现。
- Android 通知监听与系统分享是 MVP 可依赖的采集方式，但受系统与用户设置限制；用户选择范围只是过滤策略，不等于能读取该会话的全部或历史消息。
- 钉钉/飞书能否读取真实消息，**必须在目标企业实际验证**；不能以接口存在推断能力；DWS 的运行环境与 Android 可用性未验证。
- 平台接入在 MVP 中的定位：先完成连接管理、适配器骨架、Webhook 验签和可行性验证；真实消息读取按验证结果决定是否进入 P0/P1。
- 详细排期见 [MVP_ROADMAP.md](../MVP_ROADMAP.md)。
