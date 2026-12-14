# DWS Android 迁移与消息采集纵切面报告

> 日期：2026-12-14
> 状态：**部分完成**（后端消息域 + Android Room/Outbox/UI + 真实 DWS Runtime 桥已构建并在真机运行；真实钉钉认证/历史/Stream、SafeChat、JNI/AAR 未完成）
> 后续更新：DWS-M1–M6 的实时前台服务、AI 候选/任务/记忆与最新命令结果见 [DWS_FULL_IMPLEMENTATION_REPORT.md](DWS_FULL_IMPLEMENTATION_REPORT.md)。
> 上游：https://github.com/DingTalk-Real-AI/dingtalk-workspace-cli
> 审计提交：`6d7c05c95429d3cbdfd95fa8afaeea5c975f6032`
> 相关：[ADR-0009](../decisions/0009-dws-as-dingtalk-collection-core.md) · [Spike 报告](../development/DWS_ANDROID_SPIKE_REPORT.md) · [外部消息模块](../modules/external-messages.md) · [架构](DWS_ANDROID_ARCHITECTURE.md) · [上游同步](DWS_UPSTREAM_SYNC.md)

## 1. 最终架构

```text
Android (Kotlin + Compose)
├── DwsSyncScreen / MindFlowViewModel
├── DwsGateway（稳定接口）
│   ├── NativeDwsGateway（真实 DWS 桥，nativeLibraryDir + JSON-lines）
│   │   └── libdwsbridge.so（由 DWS 上游源码构建，52.5MB stripped）
│   └── MockDwsGateway（仅桥缺失时回退；isMock=true，禁止上传）
├── Room
│   ├── dws_conversations
│   ├── dws_messages
│   ├── dws_cursors
│   ├── dws_outbox
│   └── dws_account
├── DwsSyncRepository
│   ├── 历史分页/游标/去重
│   ├── 实时订阅（Mock 流）
│   ├── Outbox 入队
│   └── 上传/同步记录
├── WorkManager：DwsUploadWorker（15 分钟上传重试）
└── TokenStore：Android Keystore AES/GCM（MindFlow JWT）

Django
├── apps.external_messages
│   ├── MessageSource
│   ├── ExternalMessage
│   └── MessageSyncRecord
├── POST /api/v1/messages/ingest
├── GET  /api/v1/messages/
├── GET  /api/v1/messages/{id}
└── /api/v1/messages/sync-records
         │
    PostgreSQL 16
```

**已接入**：真实 DWS 桥可运行并返回 `version`/`auth status`；真机显示 `Native DWS vdev · 未登录`。

**未接入**：真实钉钉认证后的历史/Stream 命令尚未验证（无凭证）；后端 AI 尚未消费 `external_messages`；实时连接尚未放入前台服务。Mock 数据在 Native 模式下会被清理，且 `uploadPending` 明确禁止 Mock 上传。

## 2. 文件变更

### 后端新增

- `backend/apps/external_messages/models.py`
- `backend/apps/external_messages/serializers.py`
- `backend/apps/external_messages/services.py`
- `backend/apps/external_messages/selectors.py`
- `backend/apps/external_messages/api/__init__.py`
- `backend/apps/external_messages/api/urls.py`
- `backend/apps/external_messages/api/views.py`
- `backend/apps/external_messages/migrations/0001_initial.py`
- `backend/tests/test_messages.py`

### 后端修改

- `backend/config/urls.py`：挂载 `/api/v1/messages/`。
- `backend/apps/common/error_codes.py`：新增 `MESSAGE_NOT_FOUND`、`SYNC_NOT_FOUND`、`MESSAGE_SOURCE_INVALID`。

### Android 新增

- `data/dws/DwsModels.kt`
- `data/dws/DwsGateway.kt`
- `data/dws/MockDwsGateway.kt`
- `data/dws/NativeDwsGateway.kt`
- `data/dws/DwsGatewayFactory.kt`
- `data/dws/DwsMapper.kt`
- `data/local/DwsEntities.kt`
- `data/local/DwsDao.kt`
- `data/repository/DwsSyncRepository.kt`
- `service/DwsUploadWorker.kt`
- `ui/screens/DwsSyncScreen.kt`
- `app/src/test/.../DwsMapperTest.kt`
- `app/src/test/.../MockDwsGatewayTest.kt`

### Android 修改

- `data/local/MindFlowDatabase.kt`：数据库 v2，加入 DWS 表与 `MIGRATION_1_2`。
- `data/remote/MindFlowApi.kt`：新增 `MessageApi`。
- `data/remote/dto/ApiDtos.kt`：新增外部消息/ingest/同步 DTO。
- `MindFlowApplication.kt`：装配 DWS repository、数据库迁移、WorkManager。
- `ui/MindFlowViewModel.kt`：DWS 状态/同步/实时/上传方法。
- `ui/MindFlowApp.kt`：新增 `dws` 路由、抽屉入口。
- `android/gradle/libs.versions.toml`、`app/build.gradle.kts`：加入 WorkManager 2.10.0。
- `AndroidManifest.xml`：未新增危险权限；沿用 INTERNET/NOTIFICATIONS/NETWORK_STATE。

### DWS Runtime / 构建

- `tools/dws_bridge/main.go`：Android JSON-lines 桥（version/status/conversations/history；subscribe 返回 `stream_blocked`）。
- `tools/build_dws_bridge.sh`：从 DWS 上游 checkout 构建 `libdwsbridge.so`。
- `tools/dws_android.patch`：Android build tag 差异记录。
- `android/app/src/main/jniLibs/arm64-v8a/libdwsbridge.so`：52.5MB stripped ARM64 ELF（由上游源码构建）。
- `android/app/src/main/AndroidManifest.xml`：`extractNativeLibs=true`。
- `android/app/build.gradle.kts`：jniLibs legacy packaging + 保留 bridge 符号。

### 文档

- `docs/api/API_CONVENTIONS.md`：ingest 支持 `dingtalk`、新增字段与 `/messages/sync-records`。
- `docs/database/DATABASE.md`：记录 `conversation_type`/`attachments`/`message_sync_records`。
- `docs/modules/external-messages.md`（新增）、`docs/modules/INDEX.md`。
- `docs/README.md`、`docs/MVP_ROADMAP.md`。
- 本报告与 [Spike 报告](DWS_ANDROID_SPIKE_REPORT.md)。
- 截图：`docs/screenshots/dws/dws-sync-device.png`。

### 数据库迁移

- 生成：`external_messages.0001_initial`。
- **未对开发库执行**。测试使用隔离 PostgreSQL 测试库；真机 E2E 使用独立 `mindflow_spike` 库。
- 开发库执行需授权：`cd backend && python manage.py migrate`。

## 3. DWS 迁移情况

| 项 | 现状 |
| --- | --- |
| 上游 commit | `6d7c05c95429d3cbdfd95fa8afaeea5c975f6032` |
| 上游源码修改 | 未修改上游远端；本地构建 checkout 应用 `tools/dws_android.patch` 的 build tag 修改 |
| Android 构建 | `tools/build_dws_bridge.sh` 可从上游 commit 构建 ARM64 `libdwsbridge.so` |
| Android App 内 DWS | **已接入真实 DWS 桥**：`libdwsbridge.so` 打包进 jniLibs，`nativeLibraryDir` 执行，JSON-lines 协议；真机返回 `Native DWS vdev` |
| 当前默认网关 | 桥存在时用 `NativeDwsGateway`；桥缺失才回退 `MockDwsGateway`（UI 标注，Mock 禁止上传） |
| 真实认证/历史/Stream | **未验证**：桥的 `auth status` 返回未登录；无真实钉钉凭证；`subscribe` 返回 `stream_blocked` |
| SafeChat | Android stub，`Available=false`；加密正文不可读 |
| JNI/AAR | 未安装 NDK/gomobile，未验证 |
| 依赖/许可证 | DWS Apache 2.0；SafeChat/OpenSSL 供应商库无 Android ABI；未做完整 SPDX 扫描 |

## 4. 测试报告

### 后端

```bash
cd backend
python -m pytest
# 165 passed in 4.88s
```

覆盖：注册/登录、AI、记忆、消息 ingest/幂等/逐条拒绝/用户隔离/筛选/同步记录。

### Android

```bash
cd android
./gradlew :app:assembleDebug
./gradlew :app:testDebugUnitTest
# BUILD SUCCESSFUL
# 11 unit tests, 0 failures
```

覆盖：DWS 映射、稳定客户端 ID、Mock 分页/游标/会话、既有 DTO/错误映射测试。

### 真实 DWS Runtime 构建

```bash
DWS_REPO=<DWS checkout> ./tools/build_dws_bridge.sh
# Built: android/app/src/main/jniLibs/arm64-v8a/libdwsbridge.so
# ELF 64-bit ARM aarch64, 52,560,166 bytes, stripped
```

APK 打包后 `lib/arm64-v8a/libdwsbridge.so` 存在；安装后 `nativeLibraryDir` 中可见并由 App 执行。

### 真机验证（vivo V2196A / Android 15 / arm64）

1. 安装 `0.9.3` debug APK（含 `libdwsbridge.so`，`-PapiBaseUrl=http://127.0.0.1:8000/api/v1/` + `adb reverse`）。
2. 使用独立 `mindflow_spike` 数据库启动 Django（未迁移开发库）。
3. 真机登录 `spikeuser`（测试账号，密码已脱敏）。
4. 进入“钉钉 DWS 采集”页面：
   - 显示 `后端=native-process · Native DWS vdev`；
   - 显示 `未登录`（DWS `auth status` 真实返回）；
   - 截图：[Native DWS 真机页面](../screenshots/dws/dws-native-runtime.png)。
5. 真实钉钉认证/历史/Stream 未执行：无真实账号授权，`subscribe` 桥返回 `stream_blocked`。
6. 最新 Kotlin Mock 隔离改动已通过构建/单测；因 vivo 安装守护拒绝重装，未在设备上复测“Mock 会话清理”，但代码路径已编译。

### 历史测试说明（Mock）

早期测试构建曾在隔离 `mindflow_spike` 库验证 Mock 历史+实时上传（后端计数 8，截图 [dws-sync-device.png](../screenshots/dws/dws-sync-device.png)）。该结果仅用于验证 Room/Outbox/上传管道；**当前代码已在 `uploadPending` 中禁止 Mock 上传**，Native 模式会清理 Mock 行，Mock 不能作为真实钉钉证据。

### 级别声明

| 级别 | 结果 |
| --- | --- |
| 后端 API/幂等/隔离 | 通过 |
| Android 构建/单测 | 通过 |
| Android 真机登录/UI | 通过 |
| 真实 DWS Runtime 执行（version/auth status） | **DEVICE_TESTED** |
| Room/Outbox/WorkManager | 代码/单测通过；Mock 管道曾真机验证 |
| 真实钉钉认证/历史/Stream | **BLOCKED / NOT VERIFIED** |
| Mock 数据上传 | **已禁止**（历史测试构建除外） |
| 加密消息正文 | **不可用** |
| JNI/AAR | **NOT IMPLEMENTED** |
| 前台服务长期运行 | **NOT IMPLEMENTED** |
| 后端 AI 消费外部消息 | **NOT IMPLEMENTED** |

## 5. 未完成项

1. **AAR/JNI 未实现**：当前是 `nativeLibraryDir` 进程桥；桥二进制已打包/可执行，但正式 AAR/JNI 仍需 NDK/gomobile。
2. **真实钉钉 OAuth/设备流、历史消息、Stream：BLOCKED**：无真实凭证；桥 `subscribe` 返回 `stream_blocked`；历史/会话命令需登录后验证。
3. SafeChat Android ABI：仓库无库，加密正文 fail-closed。
4. JNI/gomobile/AAR：无 NDK/gomobile。
5. 前台服务：实时连接仍由 repository 协程/Mock 流管理，未放入前台服务。
6. 附件：仅元数据，未实现二进制下载/存储。
7. 后端 AI：`external_messages` 尚未触发任务提取/记忆候选分析。
8. 开发库迁移：未执行。
9. 完整 CLI 在 App 沙箱内运行：未验证（仅 Go 探针进程 IPC）。
10. 许可证/体积：完整 DWS CLI 约 67MB；未做最小核心抽取。

## 6. 最终状态

**部分完成。**

- 已完成：后端消息域 API、Android Room/Outbox/WorkManager、DWS 同步页面、**真实 DWS Runtime 桥构建/打包/真机执行（version/auth status）**；Mock 上传已隔离。
- 后续已实现（2026-12-14，详见 [完整报告](DWS_FULL_IMPLEMENTATION_REPORT.md)）：实时前台服务、AI 消息候选、任务 API 与候选 UI；Android 编译/单测通过，后端 172 tests 通过。
- 未完成：真实钉钉认证/历史/Stream、SafeChat、AAR/JNI、附件二进制；最新 APK 因 vivo 安装器限制未重装真机。
- 不能宣称“完整业务闭环”或“真实钉钉已接入”；只能宣称“真实 DWS Runtime 已在 Android 沙箱运行，采集链路待真实授权验证”。

下一步按 [MVP_ROADMAP §12 DWS-M1–DWS-M6](../MVP_ROADMAP.md#12-dws-android-下一阶段任务dws-m1dws-m6) 执行：真机安装回归 → 用户本人授权后分别验收历史/实时 → Keystore 包裹 DWS DEK → SafeChat → AAR/JNI。
