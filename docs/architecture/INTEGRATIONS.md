# 外部平台接入设计

> 状态：已设计；**平台能力全部为待验证**（截至 2026-12-10 未做真实账号联调）
> 相关：[总体架构](OVERVIEW.md) · [安全规范](../security/SECURITY.md) · [API 契约](../api/API_CONVENTIONS.md)

---

## 1. 基本原则

1. **适配器隔离**：每个平台一个适配器，输出统一的 `NormalizedMessage`。核心业务不得出现平台专有字段判断。
2. **能力诚实**：只写已验证的能力；未验证的标注“待验证”，并记录验证条件。
3. **最小权限**：只申请完成当前功能所需的最小 scope；宁可不做，不多要权限。
4. **凭证不出后端**：平台 Secret、access token 只存后端，应用层加密；日志和 API 响应永不回显。
5. **Webhook 必验签**：验签、防重放、限制时间窗；失败的请求不进入业务逻辑。
6. **失败可观测**：同步记录保存状态、错误码、时间；不静默吞错。

---

## 2. 能力矩阵（必须实测后更新）

> 下表是**待验证假设**，不是承诺。任何“支持/不支持”的结论都必须附验证记录。
> 验证记录模板见第 7 节。

| 能力 | Android 通知监听 | Android 系统分享 | 钉钉 | 飞书 |
| --- | --- | --- | --- | --- |
| 触发方式 | 系统通知到达 | 用户主动分享 | 机器人事件 / OpenAPI / DWS（待验证） | 事件订阅 / OpenAPI |
| 能拿到用户私人聊天全量 | 否 | 否 | **待验证（通常否）** | **待验证（通常否）** |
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

### 关于钉钉 DWS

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

- Android 通知监听与系统分享是 MVP 可依赖的采集方式，但受系统与用户设置限制。
- 钉钉/飞书能否读取真实消息，**必须在目标企业实际验证**；不能以接口存在推断能力。
- 平台接入在 MVP 中的定位：先完成连接管理、适配器骨架、Webhook 验签和可行性验证；真实消息读取按验证结果决定是否进入 P0/P1。
- 详细排期见 [MVP_ROADMAP.md](../MVP_ROADMAP.md)。
