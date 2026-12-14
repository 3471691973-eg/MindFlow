# DWS Android Runtime 架构

> 日期：2026-12-14
> 状态：已实现进程桥 Runtime（version/auth status 真机通过）；AAR/JNI、真实 Stream、前台服务未实现
> 相关：[迁移报告](DWS_ANDROID_MIGRATION_REPORT.md) · [上游同步](DWS_UPSTREAM_SYNC.md) · [许可证审计](DWS_DEPENDENCY_LICENSE_AUDIT.md) · [ADR-0009](../decisions/0009-dws-as-dingtalk-collection-core.md)

## 1. 方案对比

| 方案 | 结果 | 原因 |
| --- | --- | --- |
| A. CLI 二进制放 App 私有目录 | **采用（进程桥）** | Android App 不能执行 `/data/local/tmp`；打包到 `nativeLibraryDir` 后可执行；无需 NDK |
| B. gomobile/AAR/JNI | 未采用 | 无 NDK/gomobile；JNI 工具链与 DWS 依赖兼容性未验证 |
| C. 抽取最小 Go Runtime + IPC | **采用其思路** | 桥只暴露结构化命令，不解析终端文本；但当前桥仍复用 DWS `internal/app` 命令树 |

## 2. 实际运行方式

```text
Android App (Kotlin)
  └── NativeDwsGateway
        └── ProcessBuilder(<nativeLibraryDir>/libdwsbridge.so --jsonl)
              ├── stdin:  {"id":"...","op":"status"}
              └── stdout: {"id":"...","ok":true,"data":{...}}
```

- `libdwsbridge.so` 由 `tools/build_dws_bridge.sh` 从 DWS 上游 checkout 构建（ARM64 ELF，约 52.5MB stripped）。
- 打包进 `android/app/src/main/jniLibs/arm64-v8a/`，Manifest `extractNativeLibs=true`；安装后位于 App 私有 `nativeLibraryDir`。
- 每次请求启动一个桥进程；桥读取一行 JSON、执行、输出一行 JSON 后退出。
- 支持 ops：`version`、`status`、`conversations`、`history`；`subscribe` 返回 `stream_blocked`（未实现真实 Stream）。

## 3. 命令实现

| op | 实现 |
| --- | --- |
| `version` | `app.RawVersion()` |
| `status` | 内部执行 DWS `auth status --format json`，归一化为 `connected/displayName/status/message/version` |
| `conversations` | 内部执行 `chat list-all-conversations --format json --limit 100` |
| `history` | 内部执行 `chat message list --conversation-id ... --format json --page-all --max-items ...` |
| `subscribe` | 未实现；返回 `stream_blocked`，要求真实认证 + 前台服务 |

> 桥复用 DWS Cobra 命令树，但仍以结构化 JSON 返回；这不是“解析终端文本”，也不是最终 AAR/JNI 形态。

## 4. 目录与安全

`DwsGatewayFactory` 将以下环境变量传给桥：

```text
DWS_CONFIG_DIR   = <filesDir>/dws/config
DWS_KEYCHAIN_DIR = <filesDir>/dws/keychain
HOME             = <filesDir>/dws/config
```

- 不使用 `/.dws` 等根目录不可写路径。
- MindFlow JWT 使用 `TokenStore`（Android Keystore AES/GCM）。
- **DWS 钉钉 token 仍由 DWS 文件 DEK 保存**；尚未实现“Keystore 包裹 DWS DEK/Token”的正式 CredentialStore，标记为待完成。
- 钉钉 token 不上传 Django；日志不输出 token/消息正文。

## 5. 生命周期与限制

- 当前每个请求一个桥进程；Kotlin 侧无长期 Go Runtime。
- 实时 Stream 需要长期进程 + 前台服务；当前未实现。
- Android 15 后台/前台服务限制、OEM 电池优化未验证。
- 桥执行失败时 UI 显示真实错误；不静默回退 Mock（仅当桥文件不存在时才使用 Mock，并明确标注）。
- Mock 数据不允许上传后端；Native 状态会清理 Mock 行。

## 6. 构建命令

```bash
DWS_REPO=/path/to/dingtalk-workspace-cli \
  ./tools/build_dws_bridge.sh
```

详见 [上游同步](DWS_UPSTREAM_SYNC.md) 与 [迁移报告](DWS_ANDROID_MIGRATION_REPORT.md)。

## 7. 未解决问题

- AAR/JNI 与 NDK/gomobile 未验证。
- 真实钉钉认证/历史/Stream 未验证（无凭证）。
- SafeChat Android ABI 缺失。
- 前台服务、长连接、断线补偿、附件二进制未实现。
- 桥每次请求启动进程，延迟/内存/耗电未测。
