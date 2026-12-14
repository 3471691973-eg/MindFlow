# ADR-0009: DWS 作为钉钉消息采集核心及 Android 迁移决策

- 状态：已确定（DWS 为核心技术来源）；Android 迁移路线待验证
- 日期：2026-12-11
- 决策者：项目负责人 / AI Agent 协作
- 相关：[平台接入](../architecture/INTEGRATIONS.md) · [总体架构](../architecture/OVERVIEW.md) · [Android 规范](../development/ANDROID.md) · [MVP 路线图](../MVP_ROADMAP.md) · [ADR-0008](0008-android-first-message-collection.md)

> 本 ADR 修订 [ADR-0008](0008-android-first-message-collection.md) 中“不存在可迁移钉钉读取项目”和“通知监听为主”的结论。ADR-0008 的“Android 是最终采集运行环境”仍然有效。

## 1. 背景与纠正

此前只审计了 MindFlow 仓库，没有识别真正需要迁移的外部项目，导致错误结论：

- ~~“不存在可迁移的钉钉消息读取实现”~~；
- ~~“Android 通知监听是主要采集方案”~~；
- ~~“需要从零开发钉钉消息读取能力”~~。

实际存在的外部项目：

| 项 | 事实 |
| --- | --- |
| 项目名称 | DingTalk Workspace CLI（DWS） |
| GitHub | https://github.com/DingTalk-Real-AI/dingtalk-workspace-cli |
| 审计提交 | `6d7c05c95429d3cbdfd95fa8afaeea5c975f6032`（2026-12-11 拉取） |
| 语言 | Go（`go.mod`：`go 1.26.7`；模块 `github.com/DingTalk-Real-AI/dingtalk-workspace-cli`） |
| 许可证 | Apache License 2.0（源码文件头与 `LICENSE`） |
| 形态 | 官方开源的钉钉工作空间 CLI；以当前授权用户身份调用钉钉 MCP/OpenAPI，并提供 Stream 实时事件 |

**MindFlow 仓库本身仍然没有 DWS 代码。** 正确表述是：

> DWS 是仓库外的官方开源项目，是 MindFlow Android 钉钉采集能力的**首选技术基础**；Android 通知监听只能作为补充/备用入口，不能替代 DWS。

## 2. DWS 真实技术架构（源码依据）

| 能力 | 源码位置 | 实现要点 |
| --- | --- | --- |
| CLI 入口 | `cmd/main.go` | 初始化 telemetry、runtime context，调用 `internal/app.ExecuteWithTelemetry` |
| 命令注册 | `internal/app/root.go`、`internal/helpers/chat.go`、`internal/helpers/chat_thread.go` | Cobra 命令树；`chat message ...`、`event +listen-im` |
| 历史消息 | `internal/helpers/chat.go`、`internal/shortcut/chat/chat_message.go`、`internal/shortcut/chatmsg/` | 调用 MCP 工具，分页、去重、投影、解密账本 |
| 实时订阅 | `internal/app/event_listen_im.go`、`internal/event/personal/`、`internal/event/source/` | EventKey 编译 + 个人 Stream WebSocket + NDJSON 消费 |
| 认证 | `internal/app/auth_command.go`、`internal/auth/` | OAuth/设备流/扫码、token 刷新、profile 管理 |
| 凭证存储 | `internal/keychain/` | macOS Keychain、Linux/OpenHarmony 文件 DEK、Windows DPAPI + 注册表 |
| 消息加密 | `internal/msgcrypto/`、`internal/shortcut/chatmsg/decrypt.go` | SafeChat CGO 后端 + 钉钉批量解密策略；逐消息失败账本 |
| 附件 | `internal/shortcut/chatmsg/chatmsg.go`、`internal/helpers/chat.go` | 从消息提取 `mediaId`/`fileId`；`download-media` 仅支持 `mediaId` |
| 原生 payload | `internal/runtimepayload/` | 仅 darwin/linux/windows 的 amd64/arm64；其他平台为空实现 |
| OpenHarmony | `docs/openharmony.md`、`scripts/dev/build-openharmony.sh`、`third_party/safechat-go-sdk/lib/openharmony_arm64/` | 已有 `GOOS=openharmony GOARCH=arm64` 的纯 Go/CGO 构建；HarmonyOS PC 已验证，非生产支持 |

## 3. 历史消息读取如何实现

命令入口（`internal/helpers/chat.go`）：

- `chat message list`：指定群或单聊，调用 `list_conversation_message_v2` / `list_individual_chat_message`；
- `chat message list-all`：跨会话按时间范围，调用 `search_messages_by_time_range`；
- `chat message list-by-sender`：按发送者，调用 `search_messages_by_sender`；
- `chat message list-mentions`：@我，调用 `search_at_me_message`；
- `chat thread list-replies`：调用 `list_topic_replies`；
- `chat message search`：关键词搜索，调用 `search_messages_by_keyword`。

分页与完整性（`internal/helpers/chat_message_page_all.go`）：

- 使用服务端毫秒级 `nextCursor` 转换为下一次 `time` 边界，不依赖秒级 `createTime`；
- 按稳定 `messageId` 去重；
- 发布 `complete`、`hasMore`、`nextPage`、`stopReason`、`truncatedByPageLimit`、`truncatedByResultLimit`；
- 游标停滞、`hasMore=true` 但当前页为空、缺少 `hasMore` 时**不把部分结果称为完整**；
- 解密失败会把 `partial` 标为 true，并保留逐条失败原因（`internal/shortcut/chatmsg/decrypt.go`）。

## 4. 实时消息订阅如何实现

入口 `internal/app/event_listen_im.go`：

- `--kind`：`at-me` / `sender` / `group` / `all-direct` / `all-group`；
- `--events`：`message` / `reaction` / `read` / `recall`；
- 编译为用户级 `EventKey`（如 `EventInChat`、`EventAllGroupChat`），交给 `eventRunPersonalConsume` 复用订阅生命周期；
- 输出 NDJSON，支持 `--max-events`、`--duration`、`--dry-run`、ready marker、取消与清理。

连接层：

- `internal/event/source/personal.go`：直接使用 `gorilla/websocket`，从 ticket endpoint 取票后建连；
- 重连退避 1s → 30s（`personalReconnectMinBackoff` / `MaxBackoff`），401 时尝试刷新 token；
- `internal/event/source/dingtalk.go`：使用 `github.com/open-dingtalk/dingtalk-stream-sdk-go`，处理 SDK 事件回调；
- `internal/event/dedup/lru.go`：重连窗口内事件去重；
- 历史读取与实时订阅是**两条独立链路**，不能只完成一条就宣称迁移成功。

## 5. 认证与凭证存储

- 登录：`dws auth login` 支持 OAuth、扫码、设备流、`--token`；`dws auth logout`、`dws auth status` 管理 profile（`internal/app/auth_command.go`）。
- token 刷新：`internal/auth/` 的 `OAuthProvider`、`oidc_refresh.go`、`force_refresh.go`；Stream 401 会触发刷新重试。
- 存储：
  - macOS：System Keychain 保存 DEK，数据 AES-256-GCM；
  - Linux / OpenHarmony：文件 DEK + AES-256-GCM（`file_dek.go` 的 build tag 含 `openharmony`）；
  - Windows：DPAPI + HKCU 注册表（`keychain_windows.go`）。
- **没有 Android Keychain/Keystore 实现**；`keychain_linux.go` 的 build tag 是 `linux || openharmony`，Android 不会匹配。

## 6. SafeChat 加密消息与 Issue #1091

- SafeChat 后端通过 CGO 链接 `libsafechat.a`；build tag：
  - `internal/msgcrypto/cipher_safechat.go`：`cgo && (darwin || linux || windows || openharmony) && (amd64 || arm64)`；
  - 其他平台走 `cipher_stub.go`，`Available()==false`，打开返回 `ErrUnavailable`（fail-closed）。
- 原生库目录只有：`darwin_amd64/arm64`、`linux_amd64/arm64`、`openharmony_arm64`、`windows_amd64/arm64`；**没有 android 目录**。
- 当前消息读取会按服务端 crypto policy 尝试 SafeChat + 钉钉批量解密；单条失败进入 `decryptFailures`，并标记 `partial`。
- Issue #1091（2026-08-21 创建，2026-09-08 关闭）：
  - 报告企业加密会话中只能拿到元数据，正文是密文或 `[加密消息，无法解码]`；
  - 样本 500 条中约 70% 为疑似密文；
  - **关闭者是报告者本人，0 条公开评论，无维护者可见回复**；
  - 因此“已关闭”不等于“已修复”。当前源码已有 SafeChat 解密链路，但必须在目标企业、当前版本、真实加密会话上重新验证；不能凭 Issue 状态下结论。

## 7. Android 平台现状与直接编译障碍

Go 工具链本身支持 `android/arm64`（`go tool dist list` 可列），但 DWS 当前**没有 Android 构建目标**，直接编译会遇到：

1. **Keychain 缺失**：`keychain.go` 调用 `platformGet/platformSet/platformRemove`；实现只在 darwin/linux(含 openharmony)/windows 的 build tag 下，Android 没有实现，编译会缺符号。
2. **SafeChat 缺失**：Android 落入 `cipher_stub.go`，只能得到 fail-closed 后端；没有 `libsafechat.a` 的 Android ABI 版本。
3. **runtime payload 不支持**：`runtimepayload.LibraryName` 只接受 darwin/linux/windows；`embed_unsupported.go` 在 Android 为空；`runtimecontext/native_unsupported.go` 返回 “unsupported runtime platform”。这不影响聊天主链路，但会影响依赖原生 payload 的 Agent 元数据能力。
4. **无 gomobile/JNI 封装**：仓库没有 `gomobile`、AAR、JNI bridge 或 Android 生命周期管理代码。
5. **后台长连接限制**：Android 对后台进程/长连接有严格限制；即使 Go 核心可编译，也需要 Kotlin 前台服务、通知、电池优化引导与重连策略。

**结论**：不能用“DWS 支持 OpenHarmony/ARM64”推断“DWS 可以直接编译到 Android”。OpenHarmony 是重要先例，但不是 Android；Android 构建可行性必须单独 spike。

## 8. 候选迁移方案

### 方案 A：Go 核心编译为 Android 原生库（gomobile / c-shared + JNI）

- 可复用：历史消息、实时订阅、分页、去重、消息解析、认证流程。
- 需要新增：Android build tags、Keychain/Keystore 适配、SafeChat Android 静态库、JNI 边界、生命周期与前台服务。
- 风险：gomobile 对 Go 1.26 的支持、CGO 交叉编译、SafeChat 供应商是否提供 Android ABI、原生库崩溃对 App 的影响。
- 结论：**技术方向可行，但未验证**。

### 方案 B：DWS 作为独立进程运行

- 可在 Termux 等环境做实验，但普通 Android App 不能可靠地携带并执行任意 CLI 二进制；后台进程保活、凭证隔离、升级与审计都困难。
- 结论：**只适合实验，不作为产品方案**。

### 方案 C：Kotlin 原生重写适配层

- 可复用 DWS 的接口语义、数据结构和认证流程，但需要重新实现 MCP/HTTP、Stream WebSocket、SafeChat 解密与分页状态机。
- 风险：重复实现协议、维护成本高；容易退化成“重新造一套 DWS”。
- 结论：**仅在 Go 核心无法在 Android 运行时作为退路**。

### 方案 D：Kotlin + Go 混合架构

- Kotlin：Compose UI、权限、生命周期、Room、WorkManager、前台服务、凭证 Keystore。
- Go：DWS 核心（历史、实时、解析、标准化），通过 JNI/AAR 调用。
- 结论：**当前推荐候选**，但必须先完成 A 的 spike；在验证完成前不得写成“已确定”。

## 9. 决策

1. **DWS 是 MindFlow 钉钉消息采集的核心技术来源**；不是未经验证的假设，也不是 MindFlow 仓库内的代码。
2. **Android 是最终消息采集运行环境**；PC/Windows 是开发环境与 DWS 研究环境，不是最终产品采集入口。
3. **Android 通知监听/系统分享降级为补充能力**：用于 DWS 不可用、用户未授权或平台限制场景；不得替代 DWS。
4. **优先评估 Kotlin + Go 混合方案**；在 spike 完成前不锁定最终实现。
5. **认证只走 DWS 官方授权流程**；Android 使用 Keystore 保护凭证，**不把钉钉 token 上传到 MindFlow 后端**，不复制 Windows DPAPI 文件。
6. **加密消息必须如实标记**：无法解密时返回稳定错误/状态，不伪造正文；Issue #1091 场景必须重新实测。
7. **历史同步与实时订阅分别验收**；只完成一条不得宣称迁移成功。
8. **不修改 MindFlow 现有 `/api/v1/` 契约**；DWS 字段缺口先记录，按契约变更流程处理。

## 10. 尚未验证的问题

| 问题 | 状态 |
| --- | --- |
| DWS 在 `GOOS=android GOARCH=arm64` 下能否编译（含/不含 CGO） | 未验证；静态分析显示 Keychain 缺实现 |
| SafeChat 是否有 Android ABI 的 `libsafechat.a`、许可证与分发方式 | 未验证；仓库内没有 |
| gomobile 是否支持当前 Go 版本与 DWS 依赖 | 未验证；仓库无 gomobile 代码 |
| Android Keystore 能否承接 DWS token/DEK | 未验证；需设计 |
| 前台服务能否稳定维持 Stream 长连接与重连 | 未验证；需真机测试 |
| 企业加密消息在当前版本能否读出正文 | 未验证；Issue #1091 无公开修复结论 |
| 附件（图片/文件/语音）在 Android 的下载与存储 | 未验证；DWS 仅 `download-media` 支持 mediaId |
| 知识库/Agent 原生 payload 在 Android 的替代方案 | 未验证；runtime payload 明确不支持 |
| DWS 版本升级与 Android 适配的维护成本 | 未验证；需持续跟踪上游 |

## 11. 后续顺序（建议）

1. **Spike 0：Android 编译探针**——在独立分支/临时目录用 `GOOS=android GOARCH=arm64` 构建 `cmd`，记录所有编译错误；只做验证，不修改 MindFlow 业务代码。
2. **Spike 1：Keychain 适配**——为 Android 增加 Keystore/文件 DEK 后端，验证 token 读写与退出清理。
3. **Spike 2：SafeChat**——确认 Android ABI 静态库与授权；没有则先用 stub，明确加密消息不可读。
4. **Spike 3：Go 核心封装**——gomobile 或 c-shared + JNI，暴露历史读取、实时订阅、取消/重连。
5. **Spike 4：Kotlin 壳**——前台服务、Room、WorkManager、范围选择、状态展示。
6. **Spike 5：真机验收**——历史 + 实时分别验收；加密/附件/断网/重连/杀进程/权限撤销。
7. 通过后再更新本 ADR 为“Android 路线已确定”，并拆分实现任务。

## 12. 备选方案与复审条件

- 若 Android SafeChat 库不可获得：先做“历史/实时可读、加密消息明确不可读”的版本，不伪造正文。
- 若 Go 核心无法在 Android 稳定运行：退回 Kotlin 适配层，但必须复用 DWS 的接口语义与数据结构，不重写钉钉协议。
- 若 DWS 官方发布 Android SDK/库：优先采用官方产物，重新评估本 ADR。
- 若企业授权/合规不允许将消息传给第三方模型：DWS 采集仍需保留，但 AI 分析需另行评估。
