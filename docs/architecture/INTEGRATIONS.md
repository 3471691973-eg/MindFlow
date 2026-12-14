# 外部平台接入设计

> 状态：已设计（2026-12-14 DWS Android 实施）；**纯 Go 编译/真机、Keystore、真实 DWS Runtime 桥（Native vdev/未登录）已验证；前台服务与 AI 候选已实现待真机验证；真实钉钉认证/历史/Stream、SafeChat/JNI 待验证**
> 相关：[总体架构](OVERVIEW.md) · [安全规范](../security/SECURITY.md) · [API 契约](../api/API_CONVENTIONS.md) · [ADR-0009](../decisions/0009-dws-as-dingtalk-collection-core.md)

---

## 1. 基本原则

1. **适配器隔离**：每个平台一个适配器，输出统一的 `NormalizedMessage`。核心业务不得出现平台专有字段判断。
2. **能力诚实**：只写已验证的能力；未验证的标注“待验证”，并记录验证条件。
3. **最小权限**：只申请完成当前功能所需的最小 scope；宁可不做，不多要权限。
4. **凭证最小化**：DWS 的钉钉 token 只存 Android Keystore，**不上传 MindFlow 后端**；后端只保存 DeepSeek Key 和必要配置。日志和 API 响应永不回显凭证。
5. **Webhook 必验签**：验签、防重放、限制时间窗；失败的请求不进入业务逻辑。
6. **失败可观测**：同步记录保存状态、错误码、时间；不静默吞错。

### 1.1 运行环境与方向校正（2026-12-11，ADR-0009）

**审计事实**：

- **外部 DWS 已确认存在**：[DingTalk Workspace CLI](https://github.com/DingTalk-Real-AI/dingtalk-workspace-cli)，Go 项目，Apache 2.0；已具备历史消息读取、实时订阅、OAuth/token 刷新、分页去重、SafeChat 解密（**源码能力；Android 当前为 stub**）。
- **MindFlow 仓库内没有 DWS 代码**：`backend/apps/integrations/`、`external_messages/`、`tasks/` 仍只有 `apps.py`；Android 也只有骨架，没有 `collector/`、`NotificationListenerService`、WorkManager 依赖。
- 不能再说“不存在可迁移的钉钉读取项目”；正确说法是“DWS 在外部仓库，是首选技术基础”。

**方向**：

1. 最终采集运行环境是 **Android 手机**；PC / Windows 用于开发与 DWS 研究。
2. **DWS 历史消息 + 实时订阅是核心**；Android 通知监听/系统分享是补充能力，不得替代 DWS。
3. Android 迁移**部分验证（2026-12-14 Spike）**：纯 Go 完整 CLI 在临时 build tag 补丁 + `CGO_ENABLED=0` 下编译并在 Android 15/arm64 真机运行；Android Keystore、App 内 Go 探针进程 IPC 通过。SafeChat Android ABI、JNI/gomobile/AAR、完整 CLI App 内执行、真实钉钉历史/实时、前台服务仍未验证。
4. 采集范围由用户选择（指定群聊/私聊），默认不采集全部聊天；认证只走 DWS 官方流程。
5. 现有 `/api/v1/` 契约保持稳定；缺口字段先记录，不静默新增。

---

## 2. 能力矩阵（必须实测后更新）

> 下表是**待验证假设**，不是承诺。任何“支持/不支持”的结论都必须附验证记录。
> 验证记录模板见第 7 节。

| 能力 | Android 通知监听 | Android 系统分享 | DWS（历史 + 实时） | 飞书 |
| --- | --- | --- | --- | --- |
| 触发方式 | 系统通知到达 | 用户主动分享 | CLI/MCP 拉取 + Stream WebSocket | 事件订阅 / OpenAPI |
| 能拿到用户私人聊天全量 | 否 | 否 | **待验证**；取决于授权、企业策略、搜索权益 | 待验证 |
| 能由用户选择指定群聊/私聊 | **部分**：只能按通知中的会话标题/包名过滤 | 否（用户逐次分享） | **支持指定会话**（`chat message list` / `list-all` / `by-sender` / `group`），权限待验证 | 待验证 |
| 能拿到机器人所在群消息 | 否（只看通知摘要） | 否 | 支持指定群（DWS 以用户身份读取，非机器人） | 待验证 |
| 能拿到 @我 的消息 | 否 | 否 | 支持（`list-mentions`、`+listen-im --kind at-me`） | 待验证 |
| 历史消息回溯 | 否 | 否 | **支持**（分页、游标、去重、完整性标记） | 待验证 |
| 实时消息订阅 | 否 | 否 | **支持**（`event +listen-im`，NDJSON，重连 1s–30s） | 待验证 |
| 加密消息正文 | 否 | 否 | **Android 当前 stub，不可解密**；保留元数据并标记正文不可读；Issue #1091 需目标企业实测 | 不支持/待验证 |
| 附件/媒体 | 否 | 用户分享 | `mediaId` 可下载；`fileId` 需其它命令；类型有限 | 待验证 |
| 需要企业管理员审批 | 否 | 否 | 视应用类型/权限 | 视应用类型 |
| 需要用户授予系统权限 | 是（通知使用权） | 否（每次分享） | 否（OAuth/设备授权） | 否 |
| 内容完整性 | 可能被截断/折叠 | 用户选择的内容 | 分页/解密失败会标记 `partial`；不保证全量 | 取决于 API |
| 离线可用 | 是（本地先存） | 是（本地预览） | 部分（本地缓存；实时需网络） | 否 |

已知事实：

- **DWS 是外部 Go 项目**：历史读取与实时订阅都有源码实现（详见 §2.2），但企业权限、消息加密、搜索权益、附件访问仍需实测。
- Android `NotificationListenerService` 只能读取**通知**，不能读取应用内聊天历史；通知可能被折叠、截断或关闭，**只能作为补充**。
- Android Sharesheet 只能处理用户**主动分享**的内容，不能后台抓取。
- 因此 MVP 应以 **DWS 历史 + 实时**为核心，通知/分享作为降级路径；不能再用“通知监听是最可靠入口”作为结论。

### 2.1 采集范围与用户授权模型

产品要求“用户选择指定群聊、指定私聊，不默认采集所有聊天”。DWS 路径与通知监听路径的能力不同：

| 路径 | 能做到 | 不能做到 |
| --- | --- | --- |
| DWS 历史读取 | 授权后按会话 ID 读取历史；支持分页、游标、去重、完整性标记 | 不能绕过企业权限、消息加密、搜索权益；不能保证全量 |
| DWS 实时订阅 | 按 `kind/chat-id/sender` 订阅指定范围；NDJSON；断线重连 | 不能订阅未授权范围；长连接受 Android 后台限制 |
| 会话选择 | 通过 DWS 的群/会话查询命令列出候选，用户选择后保存 conversation_id 允许列表 | 不默认拉取所有会话；不在服务端保存钉钉 token |
| 通知监听（补充） | 按通知标题/来源包做过滤 | 不能读取历史、未通知消息或被关闭的通知 |
| 授权撤销 | 用户可退出 DWS 授权、删除本地缓存与游标 | 已上传数据需通过 MindFlow 删除接口清理 |

实现约束：

1. 允许列表（群/私聊 conversation_id）保存在 Android 本地（Room/DataStore），默认空；不得在服务端默认开启全量。
2. DWS 的历史读取与实时订阅都只使用用户选择的会话；范围外不请求、不上传。
3. **钉钉 token 只存 Android Keystore**；MindFlow 后端不接收、不保存钉钉 token。
4. 不使用无障碍服务、Hook、Root 或破解协议绕过钉钉权限；只走 DWS 官方授权。
5. 加密消息无法解密时，返回稳定错误/状态并标记 `partial`；不得用通知文本伪造正文。
6. 产品文案必须写明：DWS 能力受企业权限、消息加密、搜索权益限制；用户选择范围不等于保证全量。

### 2.2 DWS 源码审计（2026-12-11）

**项目身份**

| 项 | 值 |
| --- | --- |
| 名称 | DingTalk Workspace CLI（DWS） |
| GitHub | https://github.com/DingTalk-Real-AI/dingtalk-workspace-cli |
| 审计提交 | `6d7c05c95429d3cbdfd95fa8afaeea5c975f6032` |
| 语言/模块 | Go 1.26.7；`github.com/DingTalk-Real-AI/dingtalk-workspace-cli` |
| 许可证 | Apache License 2.0 |

**历史消息读取**（`internal/helpers/chat.go`、`internal/shortcut/chat/chat_message.go`、`internal/shortcut/chatmsg/`）：

- `chat message list`：`list_conversation_message_v2` / `list_individual_chat_message`；
- `chat message list-all`：`search_messages_by_time_range`；
- `chat message list-by-sender`：`search_messages_by_sender`；
- `chat message list-mentions`：`search_at_me_message`；
- `chat thread list-replies`：`list_topic_replies`；
- `chat message search`：`search_messages_by_keyword`。

分页与完整性（`internal/helpers/chat_message_page_all.go`）：

- 服务端毫秒 `nextCursor` → 下一次 `time` 边界；按稳定 `messageId` 去重；
- 输出 `complete`、`hasMore`、`nextPage`、`stopReason`、`truncatedByPageLimit`；
- 游标停滞/缺 `hasMore`/当前页为空时，不把部分结果称为完整。

**实时订阅**（`internal/app/event_listen_im.go`、`internal/event/source/`）：

- `event +listen-im --kind at-me|sender|group|all-direct|all-group`；
- `--events message|reaction|read|recall`；输出 NDJSON；
- 使用 `github.com/open-dingtalk/dingtalk-stream-sdk-go` + `gorilla/websocket`；
- ticket endpoint 建连；重连退避 1s–30s；401 尝试刷新 token；`internal/event/dedup/lru.go` 去重。

**认证与凭证**（`internal/app/auth_command.go`、`internal/auth/`、`internal/keychain/`）：

- OAuth / 扫码 / 设备流 / `--token`；`auth status/logout`；profile 管理；token 刷新；
- macOS：System Keychain + AES-256-GCM；
- Linux / OpenHarmony：文件 DEK + AES-256-GCM；
- Windows：DPAPI + HKCU 注册表；
- **没有 Android Keystore 专用后端**；文件 DEK 路径在 Android 可编译运行（Spike 已验），但保护弱于 Keystore。

**加密消息 / Issue #1091**：

- `internal/msgcrypto/cipher_safechat.go`：SafeChat 仅在 `cgo && (darwin|linux|windows|openharmony) && (amd64|arm64)` 编译；其他平台走 `cipher_stub.go`（`ErrUnavailable`，fail-closed）。
- 原生库目录只有 darwin/linux/openharmony/windows；**没有 Android**。
- 读取路径按 policy 尝试 SafeChat + 钉钉批量解密；失败进入 `decryptFailures` 并标记 `partial`（`internal/shortcut/chatmsg/decrypt.go`）。
- Issue #1091：报告企业加密会话只能拿元数据、正文不可读；**已关闭但关闭者是报告者本人、0 条公开评论、无可见维护者回复**；不能视为已修复。必须用目标企业、当前版本、真实加密会话重测。

**附件**：

- `internal/shortcut/chatmsg/chatmsg.go` 的 `Resources` 提取 `mediaId` / `fileId`，给出下载引用；
- `chat message download-media` 只支持 `mediaId`（`internal/helpers/chat.go`），先取临时 URL 再 HTTP GET；
- `fileId` 需钉盘/其它命令；图片/视频/语音等类型支持有限。

**Android 相关结论**：

- DWS 已有 `openharmony/arm64` 构建（`docs/openharmony.md`、`scripts/dev/build-openharmony.sh`），但**没有上游 Android 目标**；
- **Go 的 `android` 同时满足 `linux` tag**：Android 会编译 `runtimecontext/native_unix.go` 与 `agent_native.go`，引入需要 CGO 的 purego；`CGO_ENABLED=0` 直接编译失败。Spike 用临时 build tag 补丁排除 Android 的 native payload 路径后，完整 CLI 可编译并真机运行。
- `keychain_linux.go` 的 build tag 是 `linux || openharmony`；因此 Android 会编译文件 DEK 路径。Spike 已验证文件 DEK 可运行；但没有 Android Keystore 专用后端，DEK 与密文同目录，保护弱于 Keystore。
- `runtimepayload.LibraryName` 只接受 darwin/linux/windows；Android 不支持原生 payload；
- 没有 gomobile/JNI/AAR 封装；长连接需要 Android 前台服务与电池优化策略。

**结论**：DWS 的**源码能力已确认**；2026-12-14 Spike 已验证**纯 Go Android 编译/真机运行、Mock、Keystore、App 内 Go 探针进程 IPC**，实施已验证**真实 DWS Runtime 桥（Native vdev/未登录）**。**企业权限、SafeChat Android ABI、JNI/gomobile、完整 CLI App 内执行、真实钉钉历史/实时、附件完整性仍待验证**；前台服务已实现但未做锁屏/Doze/OEM 真机验证。不得把“源码存在/编译通过/Mock 通过”写成“真实钉钉已接入”，也不得用通知监听替代 DWS。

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

**钉钉 DWS 核心不在后端运行。** Android 侧新增 `collector/dws/`：Kotlin 壳 + DWS 核心（候选 Go 原生库/JNI）；后端只接收标准化后的消息。`backend/apps/integrations/` 仅保留未来平台 Webhook/连接管理的接口位置，不是 DWS 运行位置。

```
apps/integrations/
├── base.py                 # PlatformAdapter 协议、NormalizedMessage
├── dingtalk/               # 未来平台 Webhook/OAuth 预留；DWS 核心运行在 Android
│   ├── adapter.py          # 实现 PlatformAdapter（非 DWS 运行位置）
│   ├── client.py           # 仅后端侧平台调用
│   ├── auth.py             # 仅后端侧平台凭证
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

### 3.2 Android 采集层（DWS 核心 + 通知/分享补充）

```
android/.../collector/
├── dws/                 # 核心：Kotlin Adapter + DWS Go 核心（JNI/gomobile）
│   ├── auth/            # DWS 授权、token 刷新、Keystore 凭证
│   ├── history/         # 指定会话历史拉取、游标、去重
│   ├── realtime/        # Stream 订阅、重连、前台服务
│   ├── parse/           # 消息解析、标准化、加密状态
│   └── scope/           # 用户选择群聊/私聊的允许列表
├── notification/        # 补充：NotificationListenerService
└── share/               # 补充：ACTION_SEND
```

DWS 路径产出：

- `source`：`dingtalk`（表示 DWS 采集，不是通知）；
- `external_id`：DWS 消息 ID（缺失时稳定哈希）；
- `client_message_id`：客户端 UUID，用于上传幂等；
- `conversation_id`、`sender_id/name`、`content/type`、`received_at`、`metadata` 白名单；
- 历史与实时共用同一 Room outbox / WorkManager 上传通道，不新建第二套网络栈；
- 加密消息无法解密时保留 `encryptionState`/失败原因，正文不伪造。

补充路径产出（仅 DWS 不可用/未授权时）：

- `source`：`android_notification` / `android_share`；
- `external_id`：`<source>:<package>:<stable_hash>`；
- 只保留通知/分享的白名单字段；不把原始 `Bundle` 全量上传。

约束：

- 允许列表（conversation_id）在写入 outbox **之前**过滤；默认空。
- DWS 历史与实时分别验收；不能只完成一条。
- 当前 Android 代码尚未实现 DWS/通知/分享 collector；这里是设计约束，不是既有功能。
- 不做无障碍/Hook/Root；只走 DWS 官方授权。

### 3.3 凭证管理

- **DWS 的钉钉 token 只存 Android Keystore**；不上传 MindFlow 后端；不复制 Windows DPAPI 注册表/凭证文件。
- DWS 现有 Keychain 覆盖 macOS/Linux/OpenHarmony/Windows；Android 上文件 DEK 与 App 内 Android Keystore 已通过 Spike 验证，但正式 CredentialStore 封装、锁屏/系统安全状态变化仍未验证。
- 后端 `platform_connections.credentials_encrypted` 仅用于未来飞书/其它平台连接；**不承载钉钉用户 token**。
- 响应中永不返回 Secret；只返回连接状态、账号显示名、最近验证时间。
- 日志中禁止打印凭证、token、签名原文；退出登录时清理本地 token/DEK 与缓存。

---

## 4. 接入流程

### 4.1 钉钉 DWS（目标流程，待验证）

```mermaid
sequenceDiagram
  participant User as 用户
  participant App as Android MindFlow
  participant DWS as DWS 核心
  participant DT as 钉钉
  participant API as Django
  participant DB as PostgreSQL

  User->>App: 发起钉钉授权
  App->>DWS: 官方 OAuth / 设备流
  DWS->>DT: 认证
  DT-->>DWS: token
  DWS-->>App: token 存 Android Keystore（不上传后端）
  User->>App: 选择指定群聊/私聊
  App->>DWS: chat message list / event +listen-im
  DWS-->>App: 历史消息 / 实时事件（NDJSON）
  App->>API: POST /messages/ingest（标准化 + 去重键）
  API->>DB: 幂等入库 + 异步 AI
```

前置条件：

- DWS Android Spike 已完成：纯 Go 编译/真机、Mock、Keystore、Go 探针进程 IPC；SafeChat、JNI/gomobile、真实钉钉、长连接仍待验证。
- 企业权限允许读取目标会话；消息加密策略与搜索权益已确认。
- 用户明确选择会话范围；默认不采集全部聊天。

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
| `platform` | `source`（`android_notification` / `android_share` / `dingtalk` / `feishu`）；`dingtalk` 表示 DWS 采集；平台来源另有 `message_sources.kind`、`platform_connections.platform` | 已有；注意“采集通道”与“平台”语义不同 |
| `conversation_id` | `external_messages.conversation_id` | 已有；DWS 可提供；通知/分享可能为空 |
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

- Webhook 验签（未来飞书/其它平台）：签名、时间戳、随机数；拒绝过期请求（建议 5 分钟窗口）。
- 回调接口只接受平台来源；必要时限制 IP（平台 IP 段会变化，不能作为唯一手段）。
- **DWS 钉钉 token**：只存 Android Keystore；过期由 Adapter 刷新，失败提示重新授权；**不上传 MindFlow 后端**；不复制 Windows DPAPI 凭证。
- 企业数据：遵守企业管理员授权范围；不跨会话、不跨用户读取；只采集用户选择的会话。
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

- **最终采集运行环境是 Android 手机**；PC / Windows 用于开发与 DWS 研究。
- **DWS 是钉钉采集核心**：外部 Go 项目已具备历史消息读取与实时订阅源码；MindFlow 仓库内没有 DWS 代码。不能再说“不存在可迁移项目”。
- **Android 迁移部分完成（2026-12-14）**：后端消息 API/AI 候选/任务/记忆、Android Room/Outbox/WorkManager、DWS 页面、真实 DWS Runtime 桥（Native DWS vdev/未登录）与实时前台服务已实现；后端 172 tests、Android 编译/11 单测通过；Mock 上传已禁用。SafeChat Android ABI、JNI/gomobile、真实钉钉历史/实时仍未验证；最新 APK 因 vivo 安装器限制未重装真机。
- **通知监听/系统分享是补充**：不能替代 DWS，也不能描述为完整聊天记录。
- **企业加密消息（Issue #1091）必须重测**：无法解密时标记 `partial`，不伪造正文。
- 平台接入在 MVP 中的定位：DWS 适配层优先；飞书/其它平台按需验证；真实消息能力以目标企业实测为准。
- 详细排期见 [MVP_ROADMAP.md](../MVP_ROADMAP.md) 与 [ADR-0009](../decisions/0009-dws-as-dingtalk-collection-core.md)。
