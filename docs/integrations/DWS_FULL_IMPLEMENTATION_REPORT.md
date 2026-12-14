# DWS Android 完整业务闭环实施报告

> 日期：2026-12-14
> 范围：DWS-M1–DWS-M6 连续实施
> 结论：**Native DWS 进程桥、真实钉钉授权/会话列表/历史同步、实时连接、Android 数据链路、后端消息/AI 候选/任务/记忆与 UI 已实现并通过真机验证；真实实时事件到达入库、SafeChat、AAR/JNI 未验证，不能宣称完整迁移完成。**

## 1. 状态定义

| 状态 | 含义 |
| --- | --- |
| `IMPLEMENTED` | 代码已写入，未运行验证 |
| `UNIT_TESTED` | JVM/后端单测或接口测试通过 |
| `INTEGRATION_TESTED` | 多组件在后端/本机集成环境跑通 |
| `DEVICE_TESTED` | 真机运行并有人工/截图证据 |
| `REAL_DINGTALK_VERIFIED` | 真实钉钉账号授权下历史/实时分别验收 |
| `BLOCKED` | 外部条件缺失，无法继续 |
| `NOT_IMPLEMENTED` | 未开始 |

**Mock、编译通过、命令帮助、Go 探针运行均不等于真实钉钉采集。**

## 2. 执行摘要

| 阶段 | 内容 | 最终状态 | 证据/阻塞 |
| --- | --- | --- | --- |
| DWS-M1 | Go/Kotlin 正式集成 | **DEVICE_TESTED（进程桥）**；AAR/JNI `NOT_IMPLEMENTED` | `libdwsbridge.so` 打包并由 `nativeLibraryDir` 运行，真机显示 `Native DWS vdev / 未登录` |
| DWS-M2 | CredentialStore | **部分**：App 私有目录文件 DEK；Keystore 包裹 DWS DEK `NOT_IMPLEMENTED` | MindFlow JWT 使用 Keystore `TokenStore`；DWS 目录 `filesDir/dws/config|keychain` |
| DWS-M3 | SafeChat Android | `BLOCKED` / stub fail-closed | Android 无可用 SafeChat 原生 ABI；不得伪造正文 |
| DWS-M4 | 真实钉钉接入 | **部分 REAL_DINGTALK_VERIFIED** | 管理员开启 CLI 访问后授权成功；真实会话 35 个；单聊历史 37 条同步并上传；实时连接建立并显示监听，但未发送消息验证事件到达 |
| DWS-M5 | 前台服务与生命周期 | **IMPLEMENTED + UNIT_TESTED**；DEVICE_TESTED `NOT_VERIFIED` | 服务/通知/启停已实现并编译；锁屏/Doze/OEM/断网未验证 |
| DWS-M6 | 消息同步闭环 | **INTEGRATION_TESTED（后端）**；真实采集链路 `BLOCKED` | 172 backend tests；Android 11 unit tests；Mock 与真实数据/上传隔离 |

## 3. 架构

```mermaid
flowchart LR
  subgraph Android
    UI[Compose DWS 页面] --> VM[MindFlowViewModel]
    VM --> REPO[DwsSyncRepository]
    REPO --> ROOM[(Room: conversations/messages/cursors/outbox)]
    REPO --> GW[DwsGateway]
    GW --> NATIVE[NativeDwsGateway]
    NATIVE -->|ProcessBuilder + JSON-lines| BRIDGE[libdwsbridge.so<br/>DWS Go CLI bridge]
    BRIDGE -->|OAuth/token（设备本地）| DINGTALK[钉钉]
    REPO --> OUTBOX[Outbox]
    OUTBOX --> WORKER[DwsUploadWorker / 手动上传]
    REPO --> SVC[DwsStreamForegroundService<br/>实时订阅]
    SVC --> REPO
  end

  WORKER -->|POST /messages/ingest| API[Django REST API]
  API --> PG[(PostgreSQL)]
  API --> INSIGHT[MessageInsight]
  INSIGHT -->|确认| TASK[Task suggested]
  INSIGHT -->|确认| MEMORY[MemoryEntry ai_inferred]
  UI -->|insights/confirm/ignore| API
```

要点：

- **进程桥不是 AAR/JNI**：Kotlin 通过 `nativeLibraryDir/libdwsbridge.so` + JSON-lines 调用 Go；桥内再调用 DWS CLI 能力。
- **实时订阅**：桥 `subscribe` 长运行，输出 NDJSON；Kotlin 以 `channelFlow` 逐会话消费；前台服务负责生命周期。
- **凭证边界**：钉钉 token 留在 Android；MindFlow JWT 走现有 `TokenStore`（Keystore AES/GCM）；**钉钉 token 不上传后端**。
- **AI 只在后端**：Android 不持有 DeepSeek Key。

## 4. 文件变更（按类别）

### 4.1 Android

| 类别 | 文件 |
| --- | --- |
| DWS 桥接口/实现 | `android/app/src/main/java/com/mindflow/app/data/dws/{DwsGateway,DwsModels,NativeDwsGateway,MockDwsGateway,DwsGatewayFactory,DwsMapper}.kt` |
| Room | `data/local/{DwsEntities,DwsDao}.kt`、`MindFlowDatabase.kt`（v2 + `MIGRATION_1_2`） |
| 同步仓库 | `data/repository/DwsSyncRepository.kt` |
| 上传/实时服务 | `service/{DwsUploadWorker,DwsStreamForegroundService}.kt` |
| UI | `ui/screens/DwsSyncScreen.kt`、`ui/MindFlowApp.kt`、`ui/MindFlowViewModel.kt` |
| API/DTO | `data/remote/MindFlowApi.kt`、`data/remote/dto/ApiDtos.kt` |
| 构建/清单 | `app/build.gradle.kts`、`AndroidManifest.xml`、`gradle/libs.versions.toml` |
| 单测 | `app/src/test/java/com/mindflow/app/data/dws/` |
| 生成物（不提交） | `app/src/main/jniLibs/arm64-v8a/libdwsbridge.so`（52,560,166 bytes） |

### 4.2 后端

| 类别 | 文件 |
| --- | --- |
| 消息域 | `backend/apps/external_messages/{models,serializers,services,selectors,analysis}.py`、`api/`、`management/commands/process_external_messages.py`、`migrations/` |
| 任务域 | `backend/apps/tasks/{models,serializers}.py`、`api/`、`migrations/` |
| 路由/错误码 | `backend/config/urls.py`、`apps/common/error_codes.py` |
| Prompt | `apps/ai/prompts/message_analysis/v1.md`、`apps/ai/prompts.py` |
| 测试 | `backend/tests/test_messages.py`（9）、`test_message_analysis.py`（7） |

### 4.3 工具与文档

| 类别 | 文件 |
| --- | --- |
| 桥源码/构建 | `tools/dws_bridge/main.go`、`tools/build_dws_bridge.sh`、`tools/dws_android.patch` |
| 上游同步/许可 | `docs/integrations/DWS_UPSTREAM_SYNC.md`、`DWS_DEPENDENCY_LICENSE_AUDIT.md` |
| 架构/迁移 | `docs/integrations/DWS_ANDROID_ARCHITECTURE.md`、`DWS_ANDROID_MIGRATION_REPORT.md` |
| 本报告 | `docs/integrations/DWS_FULL_IMPLEMENTATION_REPORT.md` |
| 模块/路线图 | `docs/modules/external-messages.md`、`tasks.md`、`INDEX.md`、`docs/MVP_ROADMAP.md` |
| 契约/数据库 | `docs/api/API_CONVENTIONS.md`、`docs/database/DATABASE.md` |

## 5. 实际命令与结果

### 5.1 后端

```bash
cd backend
source .venv/Scripts/activate
python -m pytest -q
# exit=0；collect-only 计数 172；0 failed
python manage.py check
# System check identified no issues (0 silenced).
python manage.py makemigrations --check --dry-run
# No changes detected
```

测试覆盖：

- `test_messages.py`：ingest 逐条接受/重复/拒绝、用户隔离、筛选、同步记录。
- `test_message_analysis.py`：分析幂等、候选确认生成任务/记忆、忽略、候选 API 隔离、任务 API 幂等/状态机/筛选/越权来源消息。

> 全量测试使用隔离测试库；**开发库仍未执行迁移**（`migrations` 已生成）。

### 5.2 Android

```bash
cd android
# 本机 wrapper 指向缺失的 D:/MindFlow-cache，使用本地缓存分发与 JDK 21：
JAVA_HOME="C:/Program Files/Microsoft/jdk-21.0.9.10-hotspot" \
  <gradle-8.14.5>/bin/gradle :app:assembleDebug :app:testDebugUnitTest
# BUILD SUCCESSFUL in 30s
# app-debug.apk：55,420,022 bytes
# test-results：3 + 3 + 5 = 11 tests，0 failures，0 errors
```

> `./gradlew` 当前不可直接使用：`gradle-wrapper.properties` 的 `distributionUrl=file:///D:/MindFlow-cache/gradle-8.14.4-bin.zip` 在本机不存在。未修改该文件；需恢复 D 盘缓存或改回官方分发 URL 后再用 wrapper。

### 5.3 DWS 桥构建

```bash
# 外部 DWS 仓库 pinned commit 6d7c05c95429d3cbdfd95fa8afaeea5c975f6032
DWS_REPO=<dws-checkout> tools/build_dws_bridge.sh
# GOOS=android GOARCH=arm64 CGO_ENABLED=0
# 输出 android/app/src/main/jniLibs/arm64-v8a/libdwsbridge.so
# 52,560,166 bytes
```

桥操作：`version`、`status`、`conversations`、`history`、`subscribe`。`subscribe` 为长运行 NDJSON；未授权时返回明确错误，不伪造消息。

### 5.4 真机与安装

- 设备：vivo V2196A / Android 15，`adb devices` 可见。
- 已安装版本：`versionName=0.9.3`、`versionCode=1`；该版本包含桥并真机显示 `Native DWS vdev / 未登录`。
- 证据：[dws-native-runtime.png](../screenshots/dws/dws-native-runtime.png)、[dws-sync-device.png](../screenshots/dws/dws-sync-device.png)。
- 最新 APK（含 Mock 隔离、实时前台服务、AI 候选 UI）安装尝试：

```text
adb install -r app-debug.apk
Failure [INSTALL_FAILED_ABORTED: User rejected permissions]

adb push ... /data/local/tmp/mindflow-debug.apk
adb shell pm install -r /data/local/tmp/mindflow-debug.apk
Failure [INSTALL_FAILED_ABORTED: User rejected permissions]
```

结论：**最新构建未能在真机安装**，因此前台服务、AI 候选 UI、Mock 隔离的最新 APK 只有编译/单测证据，没有 DEVICE_TESTED 证据。未通过卸载旧版绕过（会丢失 App 数据）。

### 5.5 真实设备授权尝试（2026-12-14）

在 vivo V2196A 上通过 App 私有目录中的 DWS 二进制执行官方设备流：

```text
dws auth login --device --format json
→ 授权码 PSJL-LVQT（示例，已过期）
→ Step 2 轮询 [20]：授权成功!
→ Step 4：您暂无 CLI 数据访问权限
→ error: device authorization failed: 您暂无 CLI 数据访问权限，请联系管理员开启
→ auth status: authenticated=false / 未登录
```

结论：

- **OAuth 设备流本身已在真机走通**（能获取授权码、完成登录、换 Token）。
- **企业未开启 DWS CLI 数据访问权限**，因此 token 未持久化，`authenticated=false`，历史/实时均无法测试。
- 需要组织主管理员在 [开发者平台](https://open-dev.dingtalk.com) → **CLI Access Management** 启用；或用户在授权页点击 “Apply Now” 申请。管理员批准后重新执行 `dws auth login --device`。
- 该阻塞属于**企业权限审批**，不是代码或网络问题。

另发现并修复 Android 网络问题：CGO_ENABLED=0 的纯 Go 解析器在 App 进程内没有 `/etc/resolv.conf`，会退到 `localhost:53` 并报 `connection refused`。`tools/dws_bridge/main.go` 已设置 `net.DefaultResolver` 走 `114.114.114.114:53`（仅 Android 诊断/桥接用途，后续应改为读取系统 DNS 或使用 cgo）。

### 5.6 合并新前端后的真机 DWS 测试（2026-12-14）

设备：vivo V2196A / Android 15；APK 为合并 `pro25010220404` 新前端后的构建。

已验证：

- 登录成功（`POST /api/v1/auth/login/ 200`），新版首页正常。
- 抽屉中 `钉钉 DWS 采集` 入口正常。
- DWS 页面显示 `后端=native-process · Native DWS vdev`、`未登录`、Outbox `0/0`。
- 点击“开始实时”后：`DwsStreamForegroundService` 以 `isForeground=true`、`types=0x1`（dataSync）运行；通知渠道 `dws_stream`，标题“MindFlow 钉钉采集”，含“停止监听”动作。**前台服务真机通过。**
- 未登录时实时订阅失败并在页面显示错误，没有伪造消息。

发现并修复两个问题：

1. **旧版 Mock 数据未被清理**：早期 Mock 会话 ID 为 `cid-project` / `uid-lin` / `cid-ops`，没有新的 `mock:` 前缀，`clearMock()` 漏掉。已扩展 DAO 清理这 3 个旧 ID 及其消息/游标/Outbox。
2. **Android 读取 MAC 失败**：实时订阅报 `load access token: getting MAC address for encryption: ... netlinkrib: permission denied`。DWS 用 MAC 派生 Token 加密密码，Android App 沙箱禁止 `net.Interfaces` 的 netlink 访问。已在 DWS fork 的 `internal/security/fingerprint.go` 增加 Android 回退：使用 `DWS_CONFIG_DIR/device-fingerprint`（32 字节随机、0600）作为稳定设备指纹；`DWS_MAC_ADDRESS` 可显式覆盖。

3. **无会话时前台服务残留**：点击“开始实时”但没有已启用会话时，服务已 `startForeground`，仓库却立即返回“没有启用的会话”，通知会一直显示“监听中”。已修复为：`startRealtime()` 后若 `realtimeActive=false`，服务自行 `stopForeground` + `stopSelf`。

修复后真机回归：

- 旧 Mock 会话已从 DWS 页面消失。
- `files/dws/config/device-fingerprint` 已生成（64 hex + 换行，权限 0600），证明 Android 指纹回退实际执行。
- 直接调用桥 `history` 返回 `load access token: reading secure data file: open files/dws/config/.data: no such file or directory`，**不再出现 netlink/MAC 错误**；只缺真实授权 Token，符合组织权限未开通的现状。
- 无启用会话时点击“开始实时”显示 `错误：没有启用的会话`，前台服务不再残留（`dumpsys activity services` 计数为 0）。
- 前台服务启动时仍为 `isForeground=true`、`types=0x1`（dataSync），通知含“停止监听”。

> 真实钉钉历史/Stream 仍需组织 CLI 权限；MAC 修复的完整验证要在授权成功后加载真实 Token 时复测。

### 5.7 真实钉钉授权与历史消息验证（2026-12-14）

管理员开启组织 CLI 访问权限并完成官方设备流授权后，`auth status` 返回 `authenticated=true / token_valid=true`。

已验证（真实钉钉账号，vivo V2196A / Android 15）：

- **真实会话列表**：DWS 返回 35 个会话；修复解析后 App DWS 页面正常显示群聊/单聊列表与类型。
- **真实历史消息**：对单个真实会话执行“同步历史”，拉取 37 条、新建 37 条，后端 `message_sync_records` 记录 `status=succeeded, items_fetched=37, items_created=37, complete=true`，`external_messages` 表从 20 条增长到 57 条；App 显示“最近同步：完整 · source_complete”与“上次同步 12-14 19:15”，Outbox 待上传 0。
- 期间修复的真实兼容问题：
  1. DWS 会话列表是 `result.conversations` 嵌套，而非顶层数组；
  2. DWS CLI 部分命令直接写 `os.Stdout`，桥未捕获，Kotlin 收到空 `data:{}`；桥改为管道捕获 stdout；
  3. 历史分页实际字段为 `nextPage.time` / `nextPage.nextCursor`；桥改为单页请求 + 精确游标，避免 `--page-all` 的游标停滞错误；
  4. 消息 `createTime` 是上海时间字符串（`yyyy-MM-dd HH:mm:ss`），Kotlin 按 Asia/Shanghai 解析；
  5. 新会话默认 `enabled=true` 会导致默认采集全部聊天；改为默认关闭并新增 Room `MIGRATION_2_3` 重置已有会话为未选中；
  6. 实时事件总线要求私有运行目录，桥将 `TMPDIR` 指向 `DWS_CONFIG_DIR/tmp` 并 `chmod 0700`；订阅进程需保持 stdin 打开，Kotlin 不再在发送请求后关闭管道。

- **真实实时订阅连接**：只勾选一个群聊后点击“开始实时”，`DwsStreamForegroundService` 前台运行，通知标题“MindFlow 钉钉采集”、内容“正在监听钉钉消息”，并出现 DWS bus 子进程（`libdwsbridge.so` 父子进程）。点击“停止实时”后服务与通知立即退出；DWS bus 子进程没有消费者时按 DWS 自带 `idle_timeout=5m` 自动回收（测试中观察到停止后仍有 1 个 bus 进程，约 5 分钟后自行退出）。
- 实时订阅期间额外修复：
  1. DWS event 要求私有且短的运行目录（Android Unix socket 路径上限 108 字节），桥与 Kotlin 将 `TMPDIR` 指向 `<app>/files/dws-tmp` 并 `chmod 0700`；
  2. DWS event 会 re-exec 自身启动隐藏 `event _bus` 子进程；桥在非 `--jsonl` 参数时委托给 DWS 根命令，使 bus 子进程可运行；
  3. 订阅期间保持 stdin 打开，否则 DWS consume 视为退出信号；停止时先关闭 stdin 让 consume 退出，再销毁桥进程；
  4. 默认关闭所有会话采集并通过 `MIGRATION_2_3` 重置已有数据，采集范围完全由用户勾选。

> 本轮验证了实时连接建立、前台服务通知与停止清理；**未在测试期间发送真实群消息来验证事件到达后的入库链路**（避免代替用户发送消息）；企业加密消息（SafeChat）仍未验证。

## 6. 安全与隐私

- 钉钉 Token 只在 Android 本地；不进入 Django、不写日志、不写入文档。
- MindFlow JWT 使用 `TokenStore`（Android Keystore AES/GCM）。
- DWS 使用 App 私有目录文件 DEK；**Keystore 包裹 DWS DEK 未实现**，属于剩余风险。
- 不复制 Windows DPAPI 文件；不 Root/Hook/破解协议；不做未授权采集。
- 采集范围由用户选择会话；默认不采集全部聊天。
- Mock 数据前缀 `mock:`，真实模式下清理 Mock 行，`uploadPending` 在 Mock 网关直接返回 0；**Mock 不上传后端**。
- 日志不输出 Token、消息正文、Cookie、Refresh Token。

## 7. 已完成能力明细

### 7.1 Android

- `DwsGateway` 稳定接口；Native/Mock 工厂按 `nativeLibraryDir` 自动选择。
- Native 桥：版本、认证状态、会话列表、历史分页、实时 NDJSON。
- Room：会话/消息/游标/Outbox/账户；真实模式清理 Mock 行。
- 历史同步：游标、分页上限、去重、完整性/停止原因、同步记录上报。
- Outbox：新消息入队；WorkManager 15 分钟重试；手动上传；逐条结果回写。
- 实时：前台服务承载 `gateway.subscribe`；通知显示运行状态；支持启动/停止。
- UI：状态/版本/Mock 标签、Outbox 计数、会话开关、同步、实时、上传、AI 候选确认/忽略、最近消息。
- AI 候选：从 `/messages/insights` 加载，确认后调用后端生成任务/记忆。

### 7.2 后端

- `/messages/ingest` 幂等接收（`client_message_id` + `external_id` + dedup hash）。
- 消息列表/详情/同步记录，用户隔离与错误码。
- `MessageInsight`：task/important/memory/project；`pending/confirmed/ignored`；指纹幂等。
- `process_external_messages`：`--once/--loop/--limit/--sleep/--message-id/--force`；LLM 失败标记 `failed`。
- 确认候选：任务 → `Task(suggested, ai_extraction)`；记忆 → `ai_inferred` 记忆条目。
- 任务 API：列表筛选/排序、创建幂等、详情、编辑、软删除、确认、完成；状态机与越权校验。
- Prompt：`message_analysis/v1.md`，输入按数据处理，不执行消息内指令。

## 8. 未完成 / BLOCKED

| 项 | 状态 | 原因/边界 |
| --- | --- | --- |
| 真实钉钉 OAuth/认证 | `REAL_DINGTALK_VERIFIED`（本机测试账号/组织） | 管理员开启 CLI 访问管理后设备流成功，`authenticated=true` |
| 真实历史消息读取 | `REAL_DINGTALK_VERIFIED`（单聊 37 条） | 已拉取并上传后端，清理/分页/解析问题已修复；其他会话未逐个验收 |
| 真实 Stream 实时订阅 | **部分**：连接建立，事件到达未验证 | 前台服务监听中、bus 子进程存在；测试期间未发送群消息验证入库 |
| SafeChat 企业加密正文 | `BLOCKED` | Android 无可用原生 ABI；当前 stub/fail-closed |
| AAR/JNI（gomobile/NDK） | `NOT_IMPLEMENTED` | 当前为进程桥；未安装/验证 NDK、gomobile |
| Keystore 包裹 DWS DEK | `NOT_IMPLEMENTED` | 当前文件 DEK；剩余安全风险 |
| 附件二进制 | `NOT_IMPLEMENTED` | 仅元数据；未下载/存储 |
| Android 任务页面 | `NOT_IMPLEMENTED` | 后端任务 API 已有，UI 未开始 |
| 最新 APK 真机验证 | `DEVICE_TESTED` | 合并新前端后的 APK 已多次安装并验证登录、DWS 列表/历史/实时/DWS 页面 |
| 锁屏/Doze/OEM/断网恢复 | `NOT_VERIFIED` | 前台服务已编译，未做生命周期真机测试 |
| 开发库迁移 | `NOT_APPLIED` | 需明确授权后执行 |
| CI / OpenAPI 自动校验 | `NOT_IMPLEMENTED` | 人工检查 |

## 9. 最终状态

- **不是**“真实钉钉采集闭环全部验收完成”（实时事件到达入库、SafeChat、AAR/JNI 仍未验收）。
- 可确认（真机已验证）：Native DWS 进程桥运行；真实钉钉官方授权；真实会话列表 35 个；真实单聊历史同步 37 条并上传后端；实时连接建立与前台服务通知/停止；默认不采集全部会话；旧 Mock 数据清理；Android 编译与 11 单测通过；后端 172 tests 通过。
- 不可确认：实时新消息事件到达后的入库链路、企业加密消息（SafeChat）、AAR/JNI、锁屏/Doze/OEM 长连接、生产部署。
- 下一步优先级：① 在选中的群聊发送一条测试消息验证实时事件到达与上传；② Keystore 包裹 DWS DEK；③ SafeChat Android 可行性；④ AAR/JNI。

## 10. 变更记录

| 日期 | 变更 | 验证 |
| --- | --- | --- |
| 2026-12-14 | DWS-M1–M6 连续实施与文档归档 | 后端 172 tests、Android 11 unit tests、真机授权/会话列表/历史同步/实时连接验证；实时事件到达与 SafeChat/AAR-JNI 未验证 |
