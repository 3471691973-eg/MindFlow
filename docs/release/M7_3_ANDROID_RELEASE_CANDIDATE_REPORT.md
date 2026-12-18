# M7.3 Android 发布候选版本报告（G4）

> 日期：2026-12-15
> 版本：`0.9.3-rc.1`（versionCode `2`；基线原版本 `0.9.3`/`1`）
> 结论：**Debug 与 Release 构建成功（Release 为未签名占位配置）；真机升级安装被设备用户拒绝，真机验证 BLOCKED；Release 尚不具备正式发布条件。**

## 1. 构建环境与检查

| 项 | 结果 |
| --- | --- |
| Gradle Wrapper | 8.14.5，官方 URL `https://services.gradle.org/distributions/gradle-8.14.5-bin.zip`（已核对 `gradle-wrapper.properties`） |
| JDK | OpenJDK 21.0.9 LTS（Microsoft build）；Kotlin JVM target 17 / Java compile source-target 17 |
| Android SDK | compileSdk 36；build-tools 34.0.0/35.0.0/36.0.0；platforms android-35/36 |
| applicationId | `com.mindflow.app` |
| versionName / versionCode | `0.9.3-rc.1` / `2`（按既有版本基线升级；未降级为 0.7.x；未在 Git tag/正式发布） |
| minSdk / targetSdk | 26 / 35 |
| Kotlin 编译 | debug/release 均通过（`compileDebugKotlin`/`compileReleaseKotlin`） |
| Debug 构建 | `assembleDebug --offline` 成功 |
| Release 构建 | `assembleRelease` 成功（首次离线因未缓存 Compose group mapping 失败，联网解析该构建插件产物后成功；非代码错误） |
| Lint Vital Release | `lintVitalRelease` 通过 |
| 单元测试 + Compose UI 测试 | **46 tests，0 failed**（7 Repository 权限测试 + 21 Compose UI + 18 既有纯 JVM/DTO/格式/映射/Mock 测试） |
| Wrapper 检查 | 官方 URL、`distributionSha256Sum` 未配置（沿用既有 Wrapper；未修改） |

## 2. Release 构建配置检查

| 检查项 | 实际配置/结果 | 结论 |
| --- | --- | --- |
| applicationId / version | `com.mindflow.app` / `0.9.3-rc.1`（2） | 已设置 RC 标识 |
| minSdk / targetSdk / compileSdk | 26 / 35 / 36 | 已确认 |
| ABI | APK 含 arm64-v8a、armeabi-v7a、x86、x86_64；`libdwsbridge.so` **仅 arm64-v8a**（52,822,310 bytes，SHA-256 `9e00ada3800b0004225e91081675af9740426014703c246ec6da7fd1a8f534c1`）；其他 ABI 仅 AndroidX/Rive 原生库，缺失桥时 `DwsGatewayFactory` 显式回退 `MockDwsGateway` | 目标真机 vivo V2196A 为 arm64，具备真实 DWS 桥；非 arm64 设备不会伪装真实 DWS，但完整 DWS 仅 arm64 |
| R8 / ProGuard | `isMinifyEnabled = true`（M7.2 为 false，本轮按 ANDROID.md 规范开启）；`isShrinkResources = false`；`proguard-rules.pro` 保留 kotlinx.serialization/Retrofit 规则 | Release 已混淆压缩；构建出现 R8 Kotlin metadata 解析警告（Kotlin 2.4.21 较新，非致命）；**未在真机运行 Release 包，运行时混淆兼容性未验证（风险）** |
| 资源混淆 | R8 优化后资源路径缩短（如 network config 位于 `res/8G.xml`），资源内容核对正常 | 已检查 |
| 网络安全配置 | `src/main/res/xml/network_security_config.xml` 严格 `base-config cleartextTrafficPermitted=false`（Release APK 已核对 res/8G.xml）；本地 HTTP 例外（10.0.2.2/localhost/127.0.0.1）仅移至 `src/debug/res/xml/network_security_config.xml` | Release 禁止明文；Debug 保留本地开发明文 |
| API Base URL | Debug 默认 `http://10.0.2.2:8000/api/v1/`（可用 `-PapiBaseUrl=` 覆盖）；Release 强制 `https://`，未传参时默认占位 `https://api.mindflow.invalid/api/v1/`（不可解析）；本轮 Release 未注入真实域名 | **发布前必须通过 `-PapiBaseUrl=https://<real-domain>/api/v1/` 注入真实 HTTPS 后端地址**；占位地址不是生产配置 |
| 日志等级 | OkHttp HttpLoggingInterceptor：`BuildConfig.DEBUG` 为 `BASIC`（仅方法/URL/状态码），Release 为 `NONE` | 已确认代码配置；APK 检查无调试测试库 |
| 密钥管理 | Android 不包含 DeepSeek Key/服务端密钥；登录 token 使用 Android Keystore AES/GCM（`TokenStore`）；DWS 原生桥凭据位于 App 私有目录 `filesDir/dws`（非 Keystore 额外包裹，已知 P2） | 无硬编码 API Key；DWS keychain 为已知风险 |
| 签名配置 | `build.gradle.kts` 未配置正式 `signingConfig`，未生成/保存任何签名密钥；`app-release-unsigned.apk` 经 `apksigner verify` 确认未签名（`DOES NOT VERIFY / Missing META-INF/MANIFEST.MF`） | **明确为未签名 Release 包；不具备正式发布能力，签名密钥须由用户管理** |
| Release 包调试残留 | `debuggable` 未设置（非 debuggable）；`allowBackup=false`；dex 中未发现 `Robolectric`/`androidx.compose.ui.test`/`10.0.2.2`/`127.0.0.1:8000`；包含 Release BuildConfig 占位 HTTPS 地址 | 无测试库/调试地址残留；API 占位地址发布前必须替换 |
| Manifest 权限 | INTERNET、ACCESS_NETWORK_STATE、POST_NOTIFICATIONS、FOREGROUND_SERVICE、FOREGROUND_SERVICE_DATA_SYNC、WAKE_LOCK、RECEIVE_BOOT_COMPLETED（WorkManager 引入）、DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION | 未新增敏感权限；无读短信/联系人/定位等 |

## 3. 构建产物

| 产物 | 实际路径 | 大小 | SHA-256 | 版本 | 签名状态 |
| --- | --- | --- | --- | --- | --- |
| Debug APK | `android/app/build/outputs/apk/debug/app-debug.apk` | ~53 MB | `23e62d9e6d16dbf4a811e2928b28d4a250d33bbcd6c4d3c6325a1df08e06f334` | `0.9.3-rc.1` (2)，debuggable | Debug 签名（v2 验证通过，Android Debug 证书 SHA-256 `adf4acbdf73d05d5fddb208c2f41f04762f843c25b3c464ffc7aa7ea9bba3dd2`）；仅内部测试 |
| Release APK | `android/app/build/outputs/apk/release/app-release-unsigned.apk` | ~32 MB | `8c180c075b33131abd474d5dcc6fc14749ae11088551c9385fac69a647ee4810` | `0.9.3-rc.1` (2)，非 debuggable | **未签名**（无正式签名配置）；不可直接安装/发布 |

> 构建产物已被 `.gitignore`（`*.apk`、`android/**/build/`）忽略，未提交入库；路径为本机构建目录，不创建正式 Release/Git tag、不推送。

## 4. 真机稳定性与升级验证

设备：vivo V2196A（PD2196），Android 15 / API 35，adb 在线。检查时设备前台为系统通知栏/钉钉，用户正在使用设备。

### 4.1 覆盖安装（保留数据）尝试

| 项 | 结果 |
| --- | --- |
| 原版本 | versionName `0.9.3`，versionCode `1`（已安装 DEBUGGABLE，调试签名） |
| 新版本 | `0.9.3-rc.1`，versionCode `2`（debug APK，调试签名，与已安装同签名可覆盖升级） |
| 安装方式 | `adb install -r android/app/build/outputs/apk/debug/app-debug.apk`（保留数据；未卸载、未清除数据、未重置 DWS、未绕过安装确认） |
| 安装结果 | 失败：`Failure [INSTALL_FAILED_ABORTED: User rejected permissions]`（设备用户在系统安装确认界面拒绝） |
| 安装后设备状态 | versionCode 仍为 `1`，versionName 仍为 `0.9.3`；既有 App 数据未变 |
| 归类 | **设备端安装授权阻塞，不是 APK 构建/签名/兼容性失败证据** |

未重试、未关闭安全保护、未强制安装；需用户空闲时在手机上确认安装后再次执行。

### 4.2 真机检查项状态（本阶段新版本）

因安装被拒，以下新版本真机项 **BLOCKED/未执行**（不得声称真机通过）：

| 检查项 | M7.3 新版本状态 | 说明 |
| --- | --- | --- |
| App 首次启动/升级后启动 | BLOCKED | 安装未完成 |
| 登录状态/Token 持久化 | BLOCKED | 需安装后检查；M7.1 旧版本曾真机验证登录 |
| DWS 登录状态 / DWS Bridge 启动 / 会话列表 | BLOCKED（新版本） | 旧版本 M7.1 已验证 Native DWS vdev/会话列表；本轮未清除/重置 |
| 会话授权 UI / 三层权限开关 | BLOCKED（真机） | Robolectric Compose UI 自动化 21 项通过；非真机 |
| 消息采集 / Outbox 状态 / 撤销阻断 | BLOCKED（真机） | Repository 权限测试 7 项 + 后端 23 项通过；非真机 |
| 网络断开/恢复、分析状态、候选展示、接受/修改/忽略 | BLOCKED（真机新版本） | M7.1 旧版真机验证工作台/任务/项目；本轮 UI 自动化通过 |
| App 后台运行/重启/数据持久化 | BLOCKED（真机新版本） | Repository 重启测试在 JVM 内存 Room 覆盖；真机需安装确认 |
| 错误提示 / 退出登录 | BLOCKED（真机新版本） | 自动化覆盖部分；真机待确认 |
| 崩溃/ANR/DWS Bridge 异常退出 | 未观察到（未安装运行新包）；无法给出真机结论 | 构建与静态检查通过 |

已检查的静态/自动化证据：debug/release 构建、lintVitalRelease、单元/UI 测试 46 项、APK 结构/ABI/网络配置/签名检查均通过；不能替代真机运行结论。

## 5. 解除阻塞条件

1. 设备空闲时由用户在系统安装确认界面允许覆盖安装 `app-debug.apk`（保留数据），随后按 Skill 验证启动、登录、DWS Bridge、默认未授权 UI、授权开关、网络异常与退出登录；不在真机自动授权任何真实钉钉会话。
2. 正式发布前：用户提供并保管正式签名密钥/Kubernetes/keystore 配置（不入库）；通过 `-PapiBaseUrl=https://<real-domain>/api/v1/` 重新构建 Release 并签名；在真机验证 R8 Release 包（网络、Room、序列化）；替换占位 API 地址。
3. 若需真机验证 Release 签名包，需用户签署/安装；当前未签名包仅用于产物与配置审查。
