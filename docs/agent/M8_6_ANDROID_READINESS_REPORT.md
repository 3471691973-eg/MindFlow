# M8.6 Android 真机验收准备报告

> 日期：2026-12-15
> 结论：**自动化测试与构建 PASS；真机安装/交互验证 BLOCKED（按任务书要求需用户明确批准，本轮未执行安装/升级，未操作设备）**

## 1. 本轮加固

- `AgentCenterContent` 及相关表单/设置状态由 `remember` 改为 `rememberSaveable`：标签页、目标、模式、预算、取消/拒绝原因、工具授权范围/风险/审批模式、策略编辑字段在 Activity 重建/旋转后保持；`AgentSettingsTab` 以 Policy version 为 key 重新初始化（避免保存后旧输入覆盖）。
- 新增 Compose 状态恢复测试 `agent_center_restores_selected_tab_after_recreation`（`StateRestorationTester.emulateSavedInstanceStateRestore`）。
- 新增 Repository 401 错误映射测试 `401 token expired maps server error message`（`AUTH_TOKEN_EXPIRED` 服务端消息正确展示，不泄露堆栈）。
- 既有功能保持：首页/新目标/Plan Viewer/Run 详情/Approval Center/Tool Permissions/Agent Settings/Kill Switch；Loading/Empty/Error/Retry/Offline；`actionInFlight` 防重复点击；审批/授权/策略操作后刷新；运行状态与事件时间线展示；计划/步骤/工具结果/审批原因/失败/重试/重规划/预算/Deadline/Kill Switch 展示。

## 2. 测试与构建结果

| 项目 | 实际结果 |
| --- | --- |
| `./gradlew testDebugUnitTest --offline` | **BUILD SUCCESSFUL — 71 tests，0 failed** |
| 测试构成 | AgentRepositoryTest 9（含 401 映射/防重复提交/错误重试/审批/授权/策略/Kill Switch）；AgentCenterUiTest 16（含状态恢复）；DwsSyncRepositoryPermissionTest 7；AndroidUiAutomationTest 21；既有 DTO/格式/映射/Mock 测试 18（DtoSerialization 5、WorkbenchDto 4、AuthorizationFormat 3、DwsMapper 3、MockDwsGateway 3） |
| Compose UI 测试总数 | 37（AgentCenter 16 + 既有 21）；其余 34 为 JVM/Repository/纯逻辑测试 |
| `assembleDebug --offline` | 成功；`android/app/build/outputs/apk/debug/app-debug.apk`（约 54MB），SHA-256 `205c8e42ae5a5fd6735ee3cef466adb704a37efd831c4b2b3d01cdae71fcd2a9` |
| `assembleRelease --offline` | 成功（R8 开启，Kotlin metadata 解析非致命 warning）；`android/app/build/outputs/apk/release/app-release-unsigned.apk`（约 32MB），SHA-256 `1b7ef22122e6a31755765f41844eb5c873996316e268e9b008a6f72e6deb9e4e` |
| 版本/包信息 | `com.mindflow.app`，versionCode `2`，versionName `0.9.3-rc.1`，minSdk 26，targetSdk 35，compileSdk 36 |
| 签名状态 | Debug：APK Signature Scheme v2 验证通过（Android Debug 证书，仅内部测试）；Release：**未签名**（`apksigner verify`: DOES NOT VERIFY / Missing META-INF/MANIFEST.MF），无正式签名配置 |
| 权限清单 | INTERNET、ACCESS_NETWORK_STATE、POST_NOTIFICATIONS、FOREGROUND_SERVICE、FOREGROUND_SERVICE_DATA_SYNC、WAKE_LOCK、RECEIVE_BOOT_COMPLETED（WorkManager）、DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION；未新增短信/联系人/定位等敏感权限 |
| 网络安全配置 | Release 资源（R8 缩短为 res/8G.xml）核对为 `base-config cleartextTrafficPermitted=false`；本地 HTTP 例外仅存在于 debug 源集（10.0.2.2/localhost/127.0.0.1） |
| API Base URL | Release 当前占位 `https://api.mindflow.invalid/api/v1/`（不可解析）；正式发布必须 `-PapiBaseUrl=https://<real-domain>/api/v1/` 重新构建；Release dex 未发现 10.0.2.2/127.0.0.1:8000/Robolectric/compose-ui-test 残留 |
| ABI/Native | arm64-v8a/armeabi-v7a/x86/x86_64；`libdwsbridge.so` 仅 arm64-v8a（真机 vivo 为 arm64） |
| Wrapper/JDK | Gradle 8.14.5 官方 Wrapper；JDK 21.0.9；离线构建使用本地缓存 |

## 3. 真机验证状态与安装准备（未执行安装）

- **本轮未运行 `adb install`/升级/卸载/清数据/修改系统设置**：任务书要求“真机安装需要我明确批准。没有批准时，只完成构建和安装准备，不执行安装”。沿用历史 M7.3 设备拒绝 `INSTALL_FAILED_ABORTED: User rejected permissions`，不绕过安全确认。
- 待批准安装包信息：
  - Debug 测试包：`android/app/build/outputs/apk/debug/app-debug.apk`，versionCode 2 / `0.9.3-rc.1`，SHA-256 `205c8e42ae5a5fd6735ee3cef466adb704a37efd831c4b2b3d01cdae71fcd2a9`，Debug 签名（与设备历史安装包同为 debug 签名，理论上可保留数据覆盖升级；需设备确认）。
  - Release 未签名包仅用于静态/配置审查，不可直接安装；正式签名需用户管理密钥。
- 安装影响（待批准）：覆盖安装保留 App 数据/Room 数据库（version 4）/DWS 登录状态，不卸载/不清数据；需连接后端（USB 可用 `adb reverse tcp:8000 tcp:8000` + `-PapiBaseUrl=http://127.0.0.1:8000/api/v1/` 的 Debug 包，当前 Debug 包为默认 `10.0.2.2` 模拟器地址——若真机 USB 验证需按此重新构建，或使用局域网 HTTPS/HTTP debug 配置）；真实钉钉会话不会自动授权。
- 真机待验证清单（批准安装后）：首次/升级启动、登录/Token 持久化与过期刷新、DWS Bridge 状态/会话列表、会话授权 UI/三层开关、Agent Center 七标签真实 API 数据、创建目标/计划/运行/事件刷新、审批批准/拒绝与重复提交保护、工具权限/撤销/Kill Switch、网络断开/恢复/错误重试、App 后台/进程重启/状态刷新、页面旋转、退出登录；不得在真机自动授权真实钉钉会话或发送真实聊天给 DeepSeek。

## 4. 残余风险

- 真机交互、DWS 真实设备链路、Release R8 运行时、Token 过期端到端刷新、配置变更期间在途网络请求/操作去重仅由自动化/静态检查覆盖，未真机验证（BLOCKED）。
- Agent 状态不落地 Room（服务端为唯一事实源），离线时仅显示最近缓存状态并允许重试刷新；进程重启后需重新拉取列表/详情。
- Android 工程未使用 Hilt（沿用既有手动 DI），未在本阶段引入。
