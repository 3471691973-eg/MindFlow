# DWS 上游同步记录

> 日期：2026-12-14
> 上游：https://github.com/DingTalk-Real-AI/dingtalk-workspace-cli
> 固定 commit：`6d7c05c95429d3cbdfd95fa8afaeea5c975f6032`
> 许可证：Apache License 2.0

## 1. 集成方式

MindFlow **不复制整个 DWS 仓库**。采用：

1. 维护一个本地 DWS checkout（fork/worktree）。
2. `tools/build_dws_bridge.sh` 对该 checkout：
   - 应用 `tools/dws_android.patch` 的 Android build tag 修改；
   - 把 `tools/dws_bridge/main.go` 复制到 `spike/dwsbridge/main.go`；
   - 用 `GOOS=android GOARCH=arm64 CGO_ENABLED=0` 构建 `libdwsbridge.so`。
3. 产出的桥二进制打包进 `android/app/src/main/jniLibs/arm64-v8a/`。

上游远端不被修改、不被推送。

## 2. Android 差异

| 文件 | 修改 | 原因 |
| --- | --- | --- |
| `internal/runtimecontext/native_unix.go` | build tag 加 `&& !android` | Android 满足 `linux` tag，会引入 purego/CGO |
| `internal/runtimecontext/agent_native.go` | build tag 加 `&& !android` | 同上 |
| `internal/runtimecontext/native_unsupported.go` | 让 Android 走 unsupported 回退 | 避免 purego，保持 fail-closed |
| `spike/dwsbridge/main.go` | 新增桥（不修改上游业务代码） | JSON-lines 接口 |

差异记录在 `tools/dws_android.patch`（说明用途；构建脚本用 sed 应用）。

## 3. 构建环境

- Go 1.27.0（上游 go.mod 为 1.26.7；`GOTOOLCHAIN=local`）
- `GOOS=android` / `GOARCH=arm64` / `CGO_ENABLED=0`
- 不需要 NDK/gomobile（当前进程桥方案）
- 产物：ARM64 ELF，`interpreter /system/bin/linker64`，约 52.5MB stripped

## 4. 升级步骤

1. 拉取目标 DWS commit 到本地 fork。
2. 更新 `DWS_EXPECTED_COMMIT`/文档中的 commit。
3. 检查 `tools/dws_android.patch` 是否仍适用（build tag 是否变化）。
4. 运行 `tools/build_dws_bridge.sh`。
5. 重新构建 APK，真机验证 `Native DWS vdev / 未登录`。
6. 运行 Android 单测、后端测试；更新本文件与迁移报告。

## 5. 风险

- 桥复用 DWS Cobra 命令树，上游命令/输出变化可能影响 `conversations/history` 解析。
- `runtimecontext` build tag 变化可能重新引入 purego/CGO。
- 未提交上游 PR；升级需手动维护 patch。
- Bridge 包含大量 DWS CLI 依赖，体积约 52.5MB；尚未抽取最小核心。
