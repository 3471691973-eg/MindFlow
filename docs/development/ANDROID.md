# Android 开发规范

> 状态：已设计（2026-12-14 DWS Android Spike 校正）
> 基线：Kotlin + Jetpack Compose + MVVM + Hilt + Retrofit/OkHttp + Room + Coroutines/Flow + WorkManager
> 相关：[API 契约](../api/API_CONVENTIONS.md) · [总体架构](../architecture/OVERVIEW.md) · [安全规范](../security/SECURITY.md)
>
> **当前仓库尚未创建 `android/` 业务代码**。以下目录与命令是骨架建立后的目标形态，不是现有实现。

---

## 1. 工程与模块策略

### 1.1 MVP：单 Gradle 模块 + 按功能分包

```
android/
├── settings.gradle.kts
├── build.gradle.kts
├── gradle.properties
├── gradle/
│   └── libs.versions.toml          # 版本统一管理
├── gradlew / gradlew.bat
├── gradle/wrapper/
└── app/
    ├── build.gradle.kts
    ├── proguard-rules.pro
    ├── schemas/                    # Room schema 导出
    └── src/
        ├── main/
        │   ├── AndroidManifest.xml
        │   ├── java/com/mindflow/app/
        │   └── res/
        ├── test/                   # JVM 单元测试
        └── androidTest/            # 仪器测试
```

理由：

- MVP 一周内完成，多模块 Gradle 会增加构建配置和依赖传递成本。
- 通过**包边界 + 依赖规则**先实现低耦合；当某功能明显独立、构建时间变长时再拆模块。
- 拆分触发条件：单模块编译明显变慢、多人并行冲突频繁、功能需要独立复用。拆分方案需单独评审（见 [ADR-0005](../decisions/0005-android-single-module-hilt.md)）。

### 1.2 技术基线

| 项 | 基线 |
| --- | --- |
| 语言 | Kotlin 2.2.21 |
| Android Gradle Plugin | 8.13.2 |
| Gradle | 8.14.5 |
| JDK | 17+（当前环境 JDK 21） |
| minSdk | 26 |
| compileSdk / targetSdk | 36 |
| Compose | BOM 2026.06.01（Compose 1.11.4 / Material3 1.4.0） |
| UI | Jetpack Compose + Material 3 |
| 架构 | MVVM + Repository |
| DI | Hilt |
| 网络 | Retrofit + OkHttp + kotlinx.serialization |
| 本地库 | Room + DataStore |
| 异步 | Coroutines + Flow（禁止 `GlobalScope`） |
| 后台 | WorkManager |
| 导航 | Navigation Compose |
| 测试 | JUnit4 + kotlinx-coroutines-test + Robolectric + Compose UI Test（渲染截图）；MockWebServer/MockK 按需引入 |
| 质量 | ktlint + detekt（建议启用） |

依赖版本统一写在 `gradle/libs.versions.toml`，禁止在模块中散落硬编码版本。

---

## 2. 包结构（`com.mindflow.app`）

```
com.mindflow.app/
├── MindFlowApplication.kt        # @HiltAndroidApp
├── MainActivity.kt               # 唯一 Activity，只承载 NavHost
├── navigation/
│   ├── MindFlowNavHost.kt
│   ├── Routes.kt                 # 类型安全路由
│   └── TopLevelDestination.kt
├── core/
│   ├── network/                  # Retrofit、拦截器、ApiResult、错误映射
│   ├── database/                 # RoomDatabase、通用转换器
│   ├── datastore/                # TokenStore、SettingsStore
│   ├── di/                       # Hilt Module
│   ├── ui/                       # Theme、通用组件、通用 UiState
│   ├── model/                    # 真正跨功能共享的模型（如 User）
│   └── util/                     # 时间、哈希、文本处理
├── feature/
│   ├── auth/
│   ├── chat/
│   ├── messages/
│   ├── tasks/
│   ├── memory/
│   └── settings/
└── collector/
    ├── dws/                      # 核心：Kotlin Adapter + DWS Go 核心（历史/实时）
    ├── notification/             # 补充：NotificationListenerService
    └── share/                    # 补充：ACTION_SEND
```

### 2.1 功能包内部结构

以任务为例：

```
feature/tasks/
├── TasksRoute.kt                 # 连接 ViewModel 与无状态 Screen
├── TasksScreen.kt                # 纯 Compose UI
├── TasksViewModel.kt
├── TasksUiState.kt
├── components/                   # 仅本功能使用的组件
└── data/
    ├── TaskRepository.kt
    ├── TaskRemoteDataSource.kt
    ├── TaskLocalDataSource.kt
    ├── dto/TaskDto.kt
    ├── entity/TaskEntity.kt
    └── mapper/TaskMapper.kt
```

规则：

- 一个功能只暴露必要的入口（`XxxRoute`、`XxxRepository` 接口）；其他功能不得直接引用其 ViewModel、Screen 内部组件或 DTO。
- 跨功能共享通过 `core/` 或仓库接口，不通过复制粘贴。
- `MainActivity` 只做主题、导航和权限入口；禁止写业务逻辑。
- 单文件超过 400 行时评估拆分；不是硬性数字，但禁止“万能文件”。

---

## 3. MVVM 分层职责

```
Compose UI (无状态)
    ↓ 事件
ViewModel (状态 + 用例编排)
    ↓
Repository (单一数据源协调)
    ↓
RemoteDataSource (Retrofit) / LocalDataSource (Room、DataStore)
```

| 层 | 负责 | 不负责 |
| --- | --- | --- |
| Composable | 渲染状态、发送用户事件、导航回调 | 网络、数据库、业务判断、Context 依赖 |
| ViewModel | 持有 `StateFlow<UiState>`、调用 Repository、映射错误、一次性事件 | 直接使用 Retrofit/Room、持有 Activity/View 引用、拼 JSON |
| Repository | 组合远程/本地数据、决定缓存策略、暴露领域模型 | UI 状态、Compose 类型、权限申请 |
| DataSource | 单一数据通道（HTTP 或 DB） | 跨源协调、业务规则 |
| Mapper | DTO/Entity/Domain 转换 | 网络或 I/O |

依赖方向必须单向：`feature → core`，`core` 不反向依赖 `feature`。功能之间不得互相 import 内部实现。

---

## 4. 依赖注入（Hilt）

- `MindFlowApplication` 使用 `@HiltAndroidApp`；`MainActivity` 使用 `@AndroidEntryPoint`。
- Module 按职责拆分：`NetworkModule`、`DatabaseModule`、`RepositoryModule`、`DispatcherModule`。
- 接口绑定用 `@Binds`；提供实例用 `@Provides`。
- ViewModel 使用 `@HiltViewModel` + `@Inject constructor`。
- 协程调度器通过 `@Dispatcher(IO)` 等 qualifier 注入，测试可替换。
- 禁止在 Composable 中直接构造 Retrofit/Room；禁止 service locator 全局单例。

---

## 5. 网络层

### 5.1 约定

- 每个领域一个 Retrofit 接口，放在对应 `feature/<x>/data/` 或 `core/network`（跨功能时）。
- Base URL 通过 `BuildConfig.API_BASE_URL` 注入；模拟器默认 `10.0.2.2`。
- 真机 USB 推荐 `adb reverse tcp:8000 tcp:8000` + `-PapiBaseUrl=http://127.0.0.1:8000/api/v1/` 重新构建；也可使用局域网 IP。release 必须 HTTPS，并在构建时通过 `-PapiBaseUrl=https://<real-domain>/api/v1/` 注入（未提供时仅为不可解析占位地址）；`src/main/res/xml/network_security_config.xml` 禁止明文，本地 HTTP 例外仅存在于 `src/debug` 源集。
- JSON：kotlinx.serialization；`Json { ignoreUnknownKeys = true; explicitNulls = false }`。
- DTO 只做传输，禁止直接进入 UI；必须经 Mapper 转领域模型。
- `Authorization` 由拦截器统一添加，业务代码不手写 token。
- 请求头带 `X-Request-Id`（UUID），便于排查；服务端会回显。
- 超时：连接 10s、读 75s（AI 同步接口）、写 30s。
- 日志：仅 debug；只记录方法、URL、状态码、耗时、request_id。**禁止记录请求/响应正文**（含消息内容、Token）。

### 5.2 认证与刷新

- `AuthInterceptor` 为受保护请求添加 access token。
- `TokenAuthenticator` 处理 401：
  1. 若请求是 `/auth/login`、`/auth/refresh`，直接失败。
  2. 使用 refresh 刷新；成功则更新 TokenStore 并重放原请求一次。
  3. 并发 401 使用互斥锁/单飞，避免多次刷新导致 refresh 轮换失效。
  4. 刷新失败 → 清除令牌 → 通知导航层回登录页。
- 禁止在业务层手动捕获 401 后各自刷新。

### 5.3 错误映射

```kotlin
sealed interface ApiResult<out T> {
    data class Success<T>(val data: T) : ApiResult<T>
    data class Failure(val error: AppError) : ApiResult<Nothing>
}

sealed interface AppError {
    data object Network : AppError
    data object Timeout : AppError
    data class Unauthorized(val code: String) : AppError
    data class Api(
        val status: Int,
        val code: String,
        val message: String,
        val requestId: String?,
        val details: Map<String, List<String>>?
    ) : AppError
    data class Serialization(val cause: Throwable) : AppError
    data class Unknown(val cause: Throwable) : AppError
}
```

- `ApiResult` 只用于数据层/仓库边界；ViewModel 转成 `UiState`。
- 错误码以 [API 契约](../api/API_CONVENTIONS.md#33-错误码表) 为准，客户端集中映射为文案，禁止散落字符串。
- 用户可见错误不展示堆栈、URL 或内部 code（可放在“诊断信息”里带 request_id）。
- 重试策略：GET 与幂等 POST 最多 3 次指数退避；聊天发送不自动重试（除非使用 `client_message_id` 保证幂等）。

---

## 6. 状态管理

- 每个页面定义 `XxxUiState`：

```kotlin
sealed interface TasksUiState {
    data object Loading : TasksUiState
    data class Success(val tasks: List<Task>) : TasksUiState
    data object Empty : TasksUiState
    data class Error(val message: String, val requestId: String? = null) : TasksUiState
}
```

- ViewModel 暴露 `StateFlow<XxxUiState>`，用 `stateIn(viewModelScope, SharingStarted.WhileSubscribed(5_000), Loading)`。
- 一次性事件（导航、Snackbar）使用 `Channel<XxxEvent>` + `receiveAsFlow()`，不使用 `SharedFlow` 广播状态。
- UI 用 `collectAsStateWithLifecycle()` 收集。
- 状态必须不可变；更新用 `copy`，禁止在 UI 中修改 ViewModel 内部集合。
- 输入状态与提交状态分离（例如 `isSubmitting`、字段错误），避免一个 boolean 表示所有状态。
- 禁止在 Composable 中用 `remember` 保存需要跨重组/跨页面的业务状态。

---

## 7. Room 本地缓存

- 数据库名：`mindflow.db`；实体集中在 `core/database` 注册，按功能拆分 Entity/DAO。
- 只缓存服务端已有数据与本地 outbox；不得把本地缓存当权威源。
- DAO 返回 `Flow<List<T>>` 或 `suspend` 函数；禁止主线程查询。
- 导出 schema 到 `app/schemas/`，提交入库。
- 迁移：每次版本升级提供 `Migration`；release 禁止 `fallbackToDestructiveMigration()`；debug 可例外但需显式标注。
- 缓存策略：
  - 消息/任务：先展示缓存，再后台刷新；刷新失败保留缓存并提示。
  - 会话历史：可按需缓存最近 N 条（N 由配置决定），避免无限增长。
- 清理：定期删除超过 30 天的通知 outbox 成功记录；用户退出登录时清空该用户缓存（如果支持多账号）。
- 本地表字段命名与 API 保持一致，但 Entity 独立，不直接复用 DTO。

### 7.1 Outbox 表（本地）

```
outbox_messages
- id: Long (PK auto)
- client_message_id: String (unique)
- source: String
- payload_json: String
- status: PENDING / UPLOADING / UPLOADED / FAILED
- attempts: Int
- last_error: String?
- created_at: Long
```

上传成功或判定为 `duplicate` 后标记 `UPLOADED`；`rejected` 记录原因并停止重试。

---

## 8. 权限规范

- 默认只声明 `INTERNET`。
- `POST_NOTIFICATIONS`（Android 13+）：运行时申请，拒绝后 App 仍可正常使用。
- 通知使用权（Notification Listener）：特殊权限，通过 `Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS` 引导用户手动开启；不能静默获取。
- 不申请与功能无关的权限：不读短信、不读联系人、不读通话记录、不申请精确位置、不申请后台定位。
- 每次申请前展示用途说明；拒绝后提供“去设置”入口，不反复骚扰。
- 权限状态必须实时检查（用户可能在系统设置中撤销）。
- Manifest 中所有组件显式设置 `android:exported`；只导出必要的入口（如分享接收）。
- `android:allowBackup="false"`（MVP），或使用 data extraction rules 排除令牌与消息缓存。

---

## 9. 通知监听服务（补充）

> **实现状态（2026-12-11）**：通知监听仍是设计约束，不是既有功能。当前 Android 已接入部分业务页面（认证/对话/记忆，未联调），但**没有 `collector/` 包、`NotificationListenerService`、DWS 适配或 WorkManager 采集链路**。验收时必须区分“设计”与“已实现”。

### 9.1 声明

```xml
<service
    android:name=".collector.notification.MindFlowNotificationListener"
    android:exported="false"
    android:label="@string/notification_listener_label"
    android:permission="android.permission.BIND_NOTIFICATION_LISTENER_SERVICE">
    <intent-filter>
        <action android:name="android.service.notification.NotificationListenerService" />
    </intent-filter>
</service>
```

### 9.2 解析规则

- 只处理用户开启的来源包（默认不启用任何第三方包，由用户在设置中选择）。
- 常见包名（**必须真机确认，不可作为唯一判断**）：
  - 钉钉：`com.alibaba.android.rimet`
  - 飞书：`com.ss.android.lark`
- 提取字段：
  - `StatusBarNotification.packageName`、`postTime`、`key`
  - `Notification.EXTRA_TITLE`、`EXTRA_TEXT`、`EXTRA_BIG_TEXT`、`EXTRA_SUB_TEXT`
  - MessagingStyle 消息（注意 API 版本差异），合并为纯文本
- 跳过：
  - 本 App 自己的通知。
  - 空正文。
  - 纯媒体/进度/常驻通知（`isOngoing`）。
  - 组摘要（`FLAG_GROUP_SUMMARY`），避免与子通知重复。
- 单条正文截断到 20,000 字符，超出部分丢弃并记录（不报错）。
- 时间使用 `postTime`（毫秒）转 UTC ISO 8601；缺失时用当前时间。
- 去重键：`sha256(packageName + "|" + key + "|" + postTime + "|" + content)`；本地与 `external_id` 复用。
- 写入 outbox 后触发 WorkManager；不在监听回调中直接发网络请求。
- 监听服务可能被系统解绑：实现 `onListenerDisconnected()`，在合适时机请求重新绑定；不要假设常驻。
- 不记录正文到 Logcat；调试日志只记录包名与事件计数。
- 不采集验证码、银行等敏感通知：提供内置排除包名单，并允许用户自定义排除。

### 9.3 数据流

```
onNotificationPosted
  → 过滤/解析
  → 生成 client_message_id（UUID）与 external_id
  → Room outbox
  → WorkManager unique work "message-upload"
  → POST /messages/ingest
```

### 9.4 DWS Android 适配（核心）与范围选择（2026-12-11）

**方向**：最终采集运行环境是 Android 手机；PC / Windows 用于开发与 DWS 研究。外部项目 [DWS](https://github.com/DingTalk-Real-AI/dingtalk-workspace-cli)（Go）是钉钉历史消息与实时订阅的核心技术来源；通知监听/系统分享只作补充。详见 [ADR-0009](../decisions/0009-dws-as-dingtalk-collection-core.md)。

> **2026-12-14 Spike 结果**：纯 Go 完整 CLI 已在 Android arm64 编译/真机运行；Android Keystore、App 内 Go 探针进程 IPC 通过；SafeChat Android ABI、JNI/gomobile、完整 CLI App 内执行、真实钉钉历史/实时、前台服务未验证。详见 [Spike 报告](DWS_ANDROID_SPIKE_REPORT.md)。
>
> **2026-12-14 实施**：DWS Gateway、真实 DWS Runtime 桥（`libdwsbridge.so`，Native DWS vdev/未登录）、Room（会话/消息/游标/Outbox/账号）、同步仓库、WorkManager 上传、DWS 页面、实时前台服务与 AI 候选 UI 已实现；后端消息/AI 候选/任务/记忆闭环已测试；Mock 上传已禁用；真实钉钉认证/历史/Stream、AAR/JNI、SafeChat 仍未完成，最新 APK 未重装真机。详见 [完整报告](../integrations/DWS_FULL_IMPLEMENTATION_REPORT.md)、[迁移报告](../integrations/DWS_ANDROID_MIGRATION_REPORT.md) 与 [架构](../integrations/DWS_ANDROID_ARCHITECTURE.md)。

**模块职责**：

```
collector/dws/
├── auth/        # DWS 官方授权、token 刷新、Android Keystore
├── history/     # 指定会话历史拉取、游标、去重、完整性
├── realtime/    # event +listen-im 订阅、重连、前台服务
├── parse/       # 消息解析、标准化、加密状态
└── scope/       # 用户选择的群聊/私聊允许列表
```

- DWS 核心（Go）通过 **gomobile / c-shared + JNI** 封装为 Android 可调用库（候选方案，未验证）；Kotlin 壳负责权限、生命周期、Room、WorkManager、前台服务。
- 历史与实时共用同一 Room outbox / WorkManager 上传通道，不新建第二套网络栈。
- 如果 Go 核心无法在 Android 稳定运行，退路是 Kotlin 适配层复用 DWS 的接口语义与数据结构；不得重写整套钉钉协议。
- 通知监听/系统分享保留为补充：`source=android_notification/android_share`；DWS 采集使用 `source=dingtalk`。

**认证与范围**：

- 只走 DWS 官方 OAuth/设备流；**钉钉 token 只存 Android Keystore**，不上传 MindFlow 后端，不复制 Windows DPAPI 文件。
- 用户通过 DWS 查询群/私聊列表，选择 conversation_id 允许列表；默认空，不采集全部聊天。
- 允许列表与游标存本地（Room/DataStore）；退出登录清理 token、DEK、缓存与游标。

**能力与限制（必须向用户说明）**：

- 历史读取与实时订阅是两条独立链路，必须分别验收；只完成一条不得宣称迁移成功。
- 企业权限、消息加密（Issue #1091）、搜索权益、附件访问都可能限制结果；无法解密时标记 `partial`，不伪造正文。
- DWS 的 `chat message download-media` 仅支持 `mediaId`；`fileId` 需其它命令；图片/文件/语音类型支持有限。
- Android 后台长连接受系统限制，需要前台服务、通知与电池优化引导；断线重连退避参考 DWS（1s–30s）。
- 不得使用无障碍服务、Hook、Root、破解协议；不得用通知文本替代 DWS 历史消息。

**Android 迁移验证状态（2026-12-14 Spike）**：

已验证：

- `GOOS=android GOARCH=arm64` + `CGO_ENABLED=0` 编译完整 CLI（需临时排除 native payload）；
- Android 真机运行 `version`/`--help`/消息与事件命令帮助；
- 文件型 Keychain 跨进程持久化/删除；Android Keystore 在 App 内生成/重启复用/删除；
- App 内 Go 探针通过 `nativeLibraryDir` 执行（完整 CLI 的 App 内执行未验证）。
- 实施纵切面：真实 DWS Runtime 桥已在真机运行（version/auth status）；Mock 上传已禁用；真实钉钉历史/Stream 仍 BLOCKED。

待验证：

- `CGO_ENABLED=1` / Android NDK / gomobile / c-shared + JNI / AAR；
- SafeChat Android ABI 静态库与许可证；缺失时只能 fail-closed；
- 真实钉钉历史/实时、加密消息正文、附件下载；
- 前台服务、锁屏/Doze/OEM 后台限制、长连接稳定性。

**契约缺口**：

- 当前 `/messages/ingest` 没有 `conversation_type`、`attachments`、`source_device` 字段；DWS 能提供更多字段，但不得静默添加。
- `source_device` 可临时放入 `metadata` 白名单；其余字段需先改 [API 契约](../api/API_CONVENTIONS.md) 与 [数据库文档](../database/DATABASE.md)，再走 migration 与双端 DTO。

---

## 10. 系统分享

- 在 `ShareReceiverActivity`（或带 intent-filter 的 Activity）声明：

```xml
<intent-filter>
    <action android:name="android.intent.action.SEND" />
    <category android:name="android.intent.category.DEFAULT" />
    <data android:mimeType="text/plain" />
</intent-filter>
```

- MVP 只支持 `text/plain`；`ACTION_SEND_MULTIPLE` 与图片/文件为 P1。
- 读取 `Intent.EXTRA_TEXT`、`EXTRA_SUBJECT`；来源包名可从 `referrer` 或剪贴板替代方案获取，不可靠时留空。
- **必须先展示预览与确认**，不得静默上传。
- 未登录：保存待发送内容（内存/临时表），引导登录后继续；不得丢失用户内容。
- 上传使用 `source=android_share`、`content_type=text`。
- 用户取消或返回，不产生任何记录。

---

## 11. 后台任务（WorkManager）

| 任务 | 触发 | 约束 | 重试 |
| --- | --- | --- | --- |
| 消息上传 | outbox 有新记录 | 网络连接 | 指数退避，最多 3 次 |
| 缓存清理 | 每日（P1） | 无 | 不重试 |
| 平台同步 | 不由客户端主动拉取（P1 服务端定时） | — | — |

规则：

- 使用 `enqueueUniqueWork("message-upload", ExistingWorkPolicy.KEEP/APPEND_OR_REPLACE, ...)`。
- 每批最多 20 条；成功/重复标记完成；`rejected` 记录并移出队列。
- 401 交由统一刷新逻辑处理；刷新失败则保留队列，等待下次登录。
- 网络失败保留记录，退避重试；4xx（非 401）不无限重试。
- 不在 Worker 中做 AI 调用或长时间同步；客户端不承担后端职责。
- Worker 输入输出只传 ID，不传大对象/敏感内容。

---

## 12. 导航

- 单 Activity + Navigation Compose。
- 路由使用类型安全 API（`@Serializable` data object/class），禁止散落字符串路由。
- 顶层目的地：对话、消息、任务、我的；记忆管理放在“我的”下。
- 认证图与主图分离；启动时根据 TokenStore 决定起始图，避免闪屏后跳转。
- 登录成功清理认证返回栈；退出登录清理主图并回登录。
- 页面间传参只传 ID，不传大对象；目标页自行从 Repository 加载。
- 返回栈与底部导航使用 `popUpTo(startDestination) { saveState = true }` + `launchSingleTop` + `restoreState`。
- 深链接、外部 URL 跳转 P2；如启用必须做参数校验。

---

## 13. Compose UI 规范

- `XxxRoute` 负责收集状态和事件；`XxxScreen` 是**无状态** Composable，便于预览和测试。
- Composable 参数：`modifier: Modifier = Modifier` 放在可选参数第一位；事件回调命名为 `onXxx`。
- 不在 Composable 中创建 ViewModel（用 `hiltViewModel()` 在 Route 层）。
- 不在 Composable 中直接访问 Repository/网络/数据库。
- 使用 Material 3 主题 token（颜色、排版、间距），禁止硬编码颜色值；品牌色集中在 `core/ui/theme`。
- 文本使用 `stringResource`；MVP 仅中文也走资源，便于后续扩展。
- 组件拆分依据：可复用、可独立预览、逻辑复杂；不要为每个 `Row` 建文件。
- 列表使用稳定 `key`；长列表使用 `LazyColumn`；分页 P1 使用 Paging 3。
- 无障碍：可点击元素有语义标签；图标按钮提供 `contentDescription`；支持字体缩放。
- 预览：核心组件提供 `@Preview`，使用假数据，不依赖网络。
- 加载/空/错误三态必须有明确 UI；错误页提供重试。
- 动画克制，不做影响可读性的装饰。

---

## 14. 命名规范

| 类型 | 规则 | 示例 |
| --- | --- | --- |
| 包 | 全小写，单数/复数按语义 | `feature.tasks` |
| 类/接口 | PascalCase | `TaskRepository` |
| 函数/属性 | camelCase | `loadTasks()` |
| Composable | PascalCase，名词 | `TaskListScreen` |
| ViewModel | `<Feature>ViewModel` | `TasksViewModel` |
| UI 状态 | `<Feature>UiState` | `TasksUiState` |
| 事件 | `<Feature>Event` | `TasksEvent` |
| DTO | `<Resource>Dto` | `TaskDto` |
| Entity | `<Resource>Entity` | `TaskEntity` |
| Mapper | `<Resource>Mapper` | `TaskMapper` |
| 常量 | `UPPER_SNAKE_CASE` | `MAX_PAGE_SIZE` |
| 资源 | `前缀_语义` | `task_empty_title` |
| 测试 | 描述行为 | `` `load tasks emits error when network fails` `` |

禁止：`Manager`、`Helper`、`Util` 作为无明确职责的类名；`data`、`temp`、`list1` 等无意义命名；拼音命名。

---

## 15. 安全要求

- Token 使用 Android Keystore 保护的加密存储（实现方式在骨架阶段确定），退出登录立即清除。
- 不把 DeepSeek Key、平台 Secret、签名密码写入代码或 `BuildConfig`。
- 正式包禁止明文 HTTP；debug 的明文配置只放在 `src/debug`。
- 日志禁止输出消息正文、Token、平台凭证、用户标识。
- Room 数据库不在备份中包含（`allowBackup=false` 或 extraction rules）。
- 分享与通知内容仅在用户授权范围内采集；提供关闭开关与清理入口。
- 敏感页面可考虑 `FLAG_SECURE`（P2，按产品需要）。
- WebView 默认不使用；如未来引入，必须限制域名、禁用文件访问与 JS 桥。

---

## 16. 测试规范

### 16.1 单元测试（JVM，`src/test`）

- ViewModel：协程测试 + Turbine；覆盖加载、成功、空、错误、重试、重复提交。
- Repository：Fake Remote/Local；验证缓存与网络组合逻辑。
- Mapper：DTO ↔ Entity ↔ Domain 的双向转换，含 null/未知枚举。
- 错误映射：HTTP 状态与错误码 → `AppError`。
- 使用 `MainDispatcherRule` 替换主调度器；禁止真实延时。
- MockK 用于接口 mock；不要 mock 数据类。

### 16.2 网络层测试

- MockWebServer 验证请求路径、头、序列化、401 刷新、超时映射。
- 使用 API 契约中的示例 JSON 作为 fixture，防止字段漂移。

### 16.3 Room 测试

- 使用 in-memory database；验证 DAO 查询、唯一约束、迁移（如已有多版本）。

### 16.4 UI 测试（`src/androidTest`）

- 核心流程：登录、会话列表、发送消息、任务确认、消息列表空态/错误态。
- 使用 `createAndroidComposeRule`；避免依赖真实网络，注入 Fake Repository。
- 通知解析器可用 Robolectric 或仪器测试，覆盖：普通通知、大文本、组摘要、空正文、超长文本、敏感包排除。

### 16.5 真机验收（必须）

- 通知监听：在目标机型上授权，验证钉钉/飞书通知能进入 outbox 并上传。
- 系统分享：从浏览器/其他 App 分享文本，验证预览、上传、去重。
- 后台：锁屏、切换网络、杀进程后重试行为符合预期。
- 权限拒绝/撤销后的降级行为。

### 16.6 页面渲染截图（Robolectric）

- 位置：`app/src/test/java/com/mindflow/app/screenshot/ScreenshotTest.kt`
- 作用：在 JVM 上渲染真实 Compose 页面并输出 PNG，便于快速查看 UI 效果。
- 输出：`app/build/screenshots/`，预览页：`docs/screenshots/preview/index.html`。
- 限制：这是 JVM 渲染，不是模拟器/真机运行截图，不能替代启动、导航、网络与权限验收。
- 运行：`./gradlew :app:testDebugUnitTest --tests "com.mindflow.app.screenshot.ScreenshotTest"`。

覆盖率不作为唯一指标；核心业务逻辑应有测试，UI 不追求逐像素覆盖。

---

## 17. 构建与代码质量

- 使用 Gradle Version Catalog；禁止动态版本（`+`、`latest.release`）。
- `debug` / `release` 构建类型；release 开启 R8/混淆，保留 kotlinx.serialization、Retrofit 所需规则。
- 签名文件与密码不入库；通过本地 `keystore.properties`（已 gitignore）或 CI secret 提供。
- 开启 `-Werror`（或至少 CI 检查警告）；禁止提交带警告的明显问题。
- ktlint 格式化；detekt 检查复杂度与坏味道。
- 禁止提交 `local.properties`、`.idea/`、构建产物。
- 提交前运行：`./gradlew test lint assembleDebug`（骨架建立后写入 CI）。

---

## 18. 反模式清单

- 所有逻辑塞进 `MainActivity` 或一个 `MainViewModel`。
- Composable 直接调用 Retrofit / Room。
- DTO 直接渲染到 UI，字段改名导致全链路崩溃。
- ViewModel 持有 `Context`、`Activity`、`View`。
- 用 `GlobalScope` 发请求，页面销毁后仍更新状态。
- 在拦截器里吞掉 401 或重复刷新 token。
- 用 `runBlocking` 包网络请求。
- 用 `fallbackToDestructiveMigration` 掩盖迁移问题。
- 把消息正文写进日志。
- 为每个页面复制一套网络/错误处理代码。
- 未经确认就采集全部应用通知（应默认最小化）。
- 把通知监听 / 系统分享当作 DWS 的替代品，或描述为完整聊天记录读取。
- 在 Android spike 完成前宣称 DWS 已可直接编译/运行；DWS 有 OpenHarmony 先例，不等于 Android 可用。
- 把钉钉 token 上传 MindFlow 后端，或复制 Windows DPAPI 凭证到 Android。
- 默认采集全部群聊/私聊；采集范围必须由用户选择并可撤销。
