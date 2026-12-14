# DWS Android 迁移技术 Spike 报告（Spike 0–5）

> 日期：2026-12-14
> 状态：已完成可执行实验；部分能力受环境/凭证限制，标记为未验证
> 上游：https://github.com/DingTalk-Real-AI/dingtalk-workspace-cli
> 审计提交：`6d7c05c95429d3cbdfd95fa8afaeea5c975f6032`
> 相关：[ADR-0009](../decisions/0009-dws-as-dingtalk-collection-core.md) · [平台接入](../architecture/INTEGRATIONS.md) · [Android 规范](ANDROID.md)

## 0. 实验环境与隔离

| 项 | 值 |
| --- | --- |
| 主机 | Windows 11；Go 1.27.0 |
| 设备 | vivo V2196A，arm64-v8a，Android 15 / API 35 |
| Android SDK | build-tools 36.0.0；platforms android-35/36 |
| JDK | 21.0.9（Gradle 构建） |
| NDK | **未安装** |
| gomobile / clang / gcc | **未安装** |
| DWS 工作副本 | 独立临时目录；未修改上游 GitHub |
| MindFlow 业务代码 | **未修改** |
| 凭证 | **未使用任何真实钉钉凭证** |

> 区分：静态审计通过 ≠ 桌面构建通过 ≠ Android 交叉编译通过 ≠ 真机运行通过 ≠ 真实钉钉读取通过 ≠ 加密消息可读通过。本报告逐项标注。

---

## 1. Spike 0：Go 核心最小化与 Android 编译探针

### 1.1 结果总览

| 实验 | 结果 | 级别 |
| --- | --- | --- |
| 0A：未修改源码，完整 CLI，`CGO_ENABLED=0` | 失败：`purego` Android 实现需要 CGO | 已确认 |
| 0B：逐包编译（未修改） | `chatmsg`/`keychain`/`runtimepayload`/`apiclient` 通过；`event/auth/helpers/app/msgcrypto` 因 purego 失败 | 已确认 |
| 0C：临时排除 native payload 后编译 | **全部核心包 + 完整 CLI 通过** | 已确认 |
| 0C 真机运行 | `dws version`、`dws --help`、`chat message`、`event +listen-im` 帮助均通过 | 真机通过 |
| 0C mock 消息命令 | `chat message list --mock`、`list-all --mock` 可执行并输出 JSON | 真机 + Mock |

### 1.2 0A 失败原因

```text
# github.com/ebitengine/purego
.../purego@v0.10.2/dlfcn_android.go: undefined: cgo.Dlopen
.../purego@v0.10.2/dlfcn_android.go: undefined: cgo.Dlsym
.../purego@v0.10.2/dlfcn_android.go: undefined: cgo.Dlclose
```

根因：

- `internal/runtimecontext/native_unix.go` 的 build tag 是 `darwin || (linux && !openharmony)`；
- Go 的 `GOOS=android` **同时满足 `linux` build tag**，因此 Android 编译了 `native_unix.go`；
- 该文件引入 `purego`，而 purego 的 Android `dlfcn` 实现依赖 CGO。

### 1.3 0C 临时补丁（仅实验副本）

在独立工作副本中修改了 3 个 build tag：

```go
// internal/runtimecontext/native_unix.go
//go:build (darwin || (linux && !openharmony)) && !android

// internal/runtimecontext/agent_native.go
//go:build (darwin || windows || (linux && !openharmony)) && !android

// internal/runtimecontext/native_unsupported.go
//go:build !(darwin || windows || (linux && !openharmony && !android))
```

效果：

- Android 不再编译 native payload / purego 路径；
- 走 `native_unsupported.go` 的 fail-closed 回退（返回 “unsupported runtime platform”）；
- 聊天、认证、事件、解析、keychain 等核心包不再依赖 CGO。

> 这不是上游补丁，只是迁移可行性验证；正式迁移需要单独设计 Android 平台文件。

### 1.4 0C 编译结果

```bash
export GOMODCACHE=<temp>/gomodcache GOCACHE=<temp>/gocache
export GOTOOLCHAIN=local GOPROXY=https://goproxy.cn,direct
GOOS=android GOARCH=arm64 CGO_ENABLED=0 \
  go build -buildvcs=false -o dws-android-arm64 ./cmd
```

结果：

- 产物：ARM64 Android ELF，`interpreter /system/bin/linker64`，约 67 MB（未 strip）；
- `internal/runtimecontext`、`shortcut/chatmsg`、`msgcrypto/...`、`event/...`、`auth`、`keychain`、`runtimepayload`、`apiclient`、`helpers`、`app`、`pkg/...` 均编译通过。

### 1.5 真机运行

```text
adb push dws-android-arm64 /data/local/tmp/dws-spike
adb shell chmod 755 /data/local/tmp/dws-spike
adb shell /data/local/tmp/dws-spike version
adb shell /data/local/tmp/dws-spike --help
```

结果：

- `version`：`Version: dev / Edition: open / Architecture: MCP Static Endpoint Mode`
- `--help`：正常列出 chat/event/contact 等 MCP 服务
- `chat message --help`、`chat message list --help`、`event +listen-im --help`：正常
- `chat message list --mock`、`list-all --mock`：正常输出 JSON（mock 数据，不代表真实钉钉）

**结论：完整的 DWS CLI 可以在 Android ARM64 上编译并运行，但需要排除 native payload 的 build tag 补丁，且 `CGO_ENABLED=0`。**

---

## 2. Spike 1：SafeChat 与消息加密

### 2.1 源码事实

- `internal/msgcrypto/cipher_safechat.go` build tag：
  `cgo && (darwin || linux || windows || openharmony) && (amd64 || arm64)`
- 其他平台走 `cipher_stub.go`：`Available()==false`，`Open` 返回 `ErrUnavailable`（fail-closed）。
- `third_party/safechat-go-sdk/lib/` 只有：
  `darwin_amd64/arm64`、`linux_amd64/arm64`、`openharmony_arm64`、`windows_amd64/arm64`。
- **没有 `android_arm64` / `android_amd64` 目录。**
- `NOTICE` 说明 SafeChat 静态库内嵌 OpenSSL，归档由 SafeChat SDK 供应商提供。

### 2.2 实测结果

| 实验 | 结果 |
| --- | --- |
| `CGO_ENABLED=0` 编译 `msgcrypto` | 通过，走 stub |
| 真机 `msgcrypto.Available()` | **false**，`BackendVersion==""` |
| `CGO_ENABLED=1` 编译 | 失败：`cgo: C compiler "gcc" not found`（本机无 NDK/编译器） |
| Android ABI `libsafechat.a` | 仓库内不存在 |
| 供应商 Android 构建方式 | 未查到；待向供应商确认 |

### 2.3 结论

- **Android 解密能力：不支持 / 待验证（缺少 Android ABI 原生库）。**
- 纯 Go Android 构建必须保持 fail-closed：`Available=false`，不得伪造正文。
- 对 MindFlow 的影响：企业加密消息在 Android 上可能只能拿到元数据；必须在目标企业实测。
- 是否阻碍 MVP：**取决于产品是否要求“加密消息正文可读”**；若要求，则 SafeChat Android 库是硬前置。

---

## 3. Spike 2：Android Keystore

### 3.1 文件型 Keychain 真机测试（DWS 现有实现）

设备命令：

```bash
DWS_KEYCHAIN_DIR=/data/local/tmp/dws-keychain-persist \
  /data/local/tmp/dws-probe keychain-set
DWS_KEYCHAIN_DIR=/data/local/tmp/dws-keychain-persist \
  /data/local/tmp/dws-probe keychain-get
DWS_KEYCHAIN_DIR=/data/local/tmp/dws-keychain-persist \
  /data/local/tmp/dws-probe keychain-remove
```

结果：

- 首次 `set` 成功；新进程 `get` 成功（跨进程持久化）；
- 落盘为 `account-1.enc`（40B）+ `dek`（32B），权限 `0600`；
- `grep secret-value` 找不到明文（文件为密文）；
- `remove` 后 `exists=false`，新进程 `get` 为空。

结论：Go 的 `GOOS=android` 同时满足 `linux` build tag，因此 `keychain_linux.go` / `file_dek.go` 会被编译；DWS 的文件 DEK 路径在 Android 上可编译并可运行。但 **DEK 与密文同目录**，不是 Android Keystore 保护。

### 3.2 Android Keystore 真机测试（Kotlin App）

构建并安装最小 Kotlin APK（`com.example.dwsprobe`），在 `MainActivity` 中：

- `KeyStore.getInstance("AndroidKeyStore")`
- AES/GCM 密钥生成（`KeyGenParameterSpec`）
- 加密 `hello-keystore`，IV + 密文写入 SharedPreferences
- 重启 App 后解密
- 删除 alias 后再启动

实测结果：

| 场景 | 结果 |
| --- | --- |
| 首次运行 | `keystore=reopened=false plaintext=hello-keystore` |
| 强制停止后重启 | `keystore=reopened=true plaintext=hello-keystore` |
| `delete=true` | `keystore=deleted aliasExists=false` |
| 删除后重启 | `keystore=reopened=false plaintext=hello-keystore`（重新生成） |

结论：**Android Keystore 在 App 内可用；密钥可跨进程重启复用；删除后不可恢复。**

未验证：

- 锁屏/解锁、系统安全状态变化、生物识别变更；
- 设备丢失场景；
- Keystore 密钥与 DWS token/DEK 的正式封装（本次只验证 API 可行性）。

### 3.3 推荐凭证设计

```text
Android Keystore
  └── 保护一个 DEK（AES-GCM）
        └── 加密 DWS token / profile 数据
DWS Go 核心
  └── 只通过 Kotlin 提供的 CredentialStore 读写密文
```

约束：

- 钉钉 token 不上传 MindFlow 后端；
- 不复制 Windows DPAPI 凭证文件；
- 退出登录删除 Keystore alias + 密文 + 缓存；
- Go 核心不直接依赖 Android 私有 API，通过 JNI/接口注入。

---

## 4. Spike 3：Go + Kotlin 最小集成

### 4.1 构建结果

- 最小 Kotlin APK 构建成功：AGP 8.13.2 + Kotlin 2.4.21 + Gradle 8.14.5（离线缓存）。
- 首次 APK 911 KB；加入 Go 探针后约 5.3 MB。
- 设备安装需用户确认“未知来源/风险检测”；确认后安装成功。

### 4.2 进程 IPC 实测

| 方式 | 结果 |
| --- | --- |
| App 直接执行 `/data/local/tmp/dws-probe` | **失败**：`error=13, Permission denied` |
| App 执行 `nativeLibraryDir/libdwsprobe.so`（Go 探针打包为 native lib） | **成功**：`exit=0 out=text=hello android ...` |
| Java `app_process` 执行 `/data/local/tmp/dws-spike version` | 成功（shell UID；不是 App 沙箱） |
| App 执行 `/data/local/tmp/dws-spike` | 失败：Permission denied |

结论：

- **Android App 不能可靠执行 `/data/local/tmp` 的二进制；**
- 把 Go 二进制打包进 `nativeLibraryDir` 后，App 可以 `Runtime.exec` 执行；但这是一种“可执行文件伪装成 .so”的工程手段，不是推荐的产品架构；
- **推荐 JNI/AAR（gomobile 或 c-shared + JNI）**，进程 IPC 只作为降级/隔离方案。

### 4.3 JNI/gomobile 验证状态

| 实验 | 结果 |
| --- | --- |
| `go build -buildmode=c-shared` + `CGO_ENABLED=0` | 失败：`requires external (cgo) linking` |
| `go build -buildmode=c-shared` + `CGO_ENABLED=1` | 失败：`gcc not found`（无 NDK） |
| `gomobile` | 未安装 |
| Android NDK | 未安装 |

结论：**JNI/gomobile 路线未验证，受环境阻塞；需要 NDK + gomobile/c-shared 工具链。**

---

## 5. Spike 4：消息读取与实时订阅

### 5.1 可在 Android 上执行的部分

- `chat message list --mock`：成功，输出 `complete/hasMore/stopReason/failures` 等字段；
- `chat message list-all --mock`：成功输出 mock 结果，并正确报告“分页状态不可证明完整”；
- `event +listen-im --help`：成功；
- `auth status`：在 `DWS_CONFIG_DIR`/`DWS_KEYCHAIN_DIR` 下返回“未登录”，不崩溃。

### 5.2 Android 运行时适配发现

- 未设置配置目录时，`event +listen-im` 尝试 `mkdir /.dws`，在 Android 上失败：
  `read-only file system`。
- 设置 `DWS_CONFIG_DIR=/data/local/tmp/dws-config` 后，错误变为“读取 access token 文件失败”，说明配置路径可迁移。
- **Android 实现必须把 `DWS_CONFIG_DIR`、`DWS_KEYCHAIN_DIR` 指到 App 私有目录。**

### 5.3 未验证

- 真实钉钉历史消息读取（需要真实用户授权）；
- 真实实时订阅（需要 token + 订阅权限）；
- 分页/游标/去重/断线重连在真实网络下的行为；
- 加密消息正文（SafeChat 不可用）；
- 附件下载（`mediaId` / `fileId`）。

结论：**历史/实时代码路径与 Mock 路径已在 Android 真机跑通；真实钉钉链路未验证，不能宣称“已迁移成功”。**

---

## 6. Spike 5：Android 生命周期

### 6.1 已验证

- 最小 Kotlin App 可启动、后台线程执行、`run-as` 读取结果；
- App 进程内 Keystore 可用；
- App 内执行打包的 Go 探针可用。

### 6.2 未验证 / 设计结论

- 未实现前台服务、通知渠道、`FOREGROUND_SERVICE` 权限与类型；
- 未测试锁屏、Doze、电池优化、OEM 后台限制、网络切换、进程被杀恢复；
- **WorkManager 不适合维持持续 WebSocket 长连接**；实时连接应由前台服务 + 独立生命周期管理，WorkManager 只用于历史补同步/上传重试；
- 实时连接需要用户可见状态、停止入口、错误提示与重连退避。

结论：**Android 生命周期未实测；正式实现前必须单独做前台服务与 OEM 兼容性验证。**

---

## 7. 依赖与许可证风险

| 项 | 结论 |
| --- | --- |
| DWS 许可证 | Apache License 2.0 |
| Go 模块 | 约 85 个模块；直接依赖约 27 个（charmbracelet、cobra、gorilla/websocket、dingtalk-stream-sdk-go、gojq、protobuf 等） |
| SafeChat 原生库 | 仓库内无 Android ABI；归档由供应商提供；内嵌 OpenSSL（Apache 2.0 + OpenSSL exception） |
| third_party/cobra | 有 LICENSE.txt |
| third_party/aem-go-sdk | 有 README，未见独立 LICENSE 文件；需在正式分发前确认 |
| 完整 SPDX/许可证扫描 | **未执行**；正式发布前需逐项审计 |

风险：

- SafeChat Android 库的许可证/分发授权未知；
- 直接依赖较多，Android 包体积与维护成本需评估；
- 原生库 ABI/NDK 版本兼容性未验证。

---

## 8. 推荐架构（基于本轮证据）

```text
Android App (Kotlin)
├── UI / 权限 / 生命周期 / 前台服务
├── Room（消息缓存、游标、outbox）
├── WorkManager（历史补同步、上传重试）
├── CredentialStore（Android Keystore 封装 DEK）
└── DWS Adapter
      └── Go 核心（历史 / 实时 / 解析 / 认证）
            ├── 首选：gomobile / c-shared + JNI（AAR）
            └── 备选：进程 IPC（打包为 nativeLibraryDir 可执行文件）
```

关键迁移补丁/适配：

1. Android build tag：排除 native payload / purego 路径（临时补丁已验证）。
2. `DWS_CONFIG_DIR`、`DWS_KEYCHAIN_DIR` 指向 App 私有目录。
3. Keychain：文件 DEK 可用，但建议用 Android Keystore 包裹 DEK。
4. SafeChat：无 Android ABI 时 fail-closed；加密正文可能不可读。
5. 长连接：前台服务 + 通知，不用 WorkManager 维持 WebSocket。
6. 凭证：钉钉 token 不上传 MindFlow 后端。

---

## 9. 尚未解决的问题

| 问题 | 状态 | 下一步 |
| --- | --- | --- |
| DWS 上游是否接受 Android build tag 补丁 | 未验证 | 与上游沟通或维护 fork |
| SafeChat Android ABI 库/许可证 | 未验证 | 向供应商申请/确认 |
| JNI/gomobile/AAR | 未验证 | 安装 NDK + gomobile，做最小 AAR |
| 前台服务长连接稳定性 | 未验证 | 真机 + OEM 矩阵 |
| 真实钉钉历史/实时 | 未验证 | 真实授权测试账号 |
| 加密消息正文 | 未验证 | 企业加密会话实测 |
| 附件下载 | 未验证 | `mediaId`/`fileId` 真机测试 |
| 许可证完整扫描 | 未完成 | SPDX/许可证工具 + 法务确认 |

---

## 10. 下一阶段建议

1. **决定是否需要加密消息正文**；若需要，先解决 SafeChat Android ABI，否则按 fail-closed 设计。
2. **安装 NDK + gomobile**，做最小 AAR：Kotlin 调用 Go `ParseHello`；验证 JNI 边界与崩溃隔离。
3. **实现前台服务原型**：启动/停止、通知、重连、锁屏/Doze/OEM 测试。
4. **用真实授权账号**跑历史 + 实时两条链路，分别验收。
5. **再决定最终架构**：AAR/JNI 优先，进程 IPC 仅备选。
6. 正式开发前完成依赖/许可证扫描与上游补丁策略。

---

## 11. 归档结论

**MindFlow 已经完成 DWS 纯 Go 核心在 Android ARM64 上的初步真机运行验证，但尚未完成 Go/Kotlin 正式集成、SafeChat 解密、真实钉钉历史/实时接入和 Android 前台服务生命周期验证。因此当前状态是 Android 移植取得阶段性突破，尚不能称为完整移植成功。**

补充说明：

- 测试 APK：`com.example.dwsprobe`（最小 Kotlin 探针，仅用于 Spike；可 `adb uninstall com.example.dwsprobe` 清理）。
- 完整 CLI 的 App 内执行未验证；App 内通过的是最小 Go 探针（`nativeLibraryDir`）。
- 临时 build tag 补丁仅存在于独立实验副本，**未修改 DWS 上游，也未提交上游 PR**。
- 下一阶段正式任务见 [MVP_ROADMAP §12 DWS-M1–DWS-M6](../MVP_ROADMAP.md#12-dws-android-下一阶段任务dws-m1dws-m6)。
- 相关决策：[ADR-0009](../decisions/0009-dws-as-dingtalk-collection-core.md)。
