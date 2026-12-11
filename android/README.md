# MindFlow AI · Android 客户端

Kotlin + Jetpack Compose + Room + Retrofit + NotificationListenerService。

界面采用「欢迎页 + AI 优先 + 汉堡抽屉」结构：启动先显示 IP 与今日待办/重要消息两张薄荷绿卡片轮播；两张都看过、滑到「重要消息」后，右侧才出现「进入」，点击后进入 AI 助手；AI 助手不再承载任务/消息卡片，其他页面全部收进左上角抽屉，不使用底部 Tab。视觉采用黑白 + 薄荷绿、超大数字、圆角卡片的金融感极简风格；代码日志保留纯黑墨块。主题定义在 `ui/theme/`。

> ✅ 已在 Windows 本机完成构建（`assembleDebug` 成功），并安装到 Android 37 模拟器运行通过。构建过程补装了 SDK Platform 35；项目路径含中文，已通过 `android.overridePathCheck=true` 处理。

## 环境

- Android Studio Ladybug / Meerkat 或更新版本
- JDK 17 或 Android Studio 自带 JBR 21（不要用系统 Java 25 跑 Gradle）
- Android SDK Platform 35、Build-Tools 35.0.0（缺失时 AGP 会自动下载）
- Gradle 8.13 + AGP 8.7.3 + Kotlin 2.0.21
- 已包含 `gradlew.bat`、`gradlew` 与 `gradle-wrapper.jar`

## 构建（PowerShell）

```powershell
cd MindFlow\android

# 如果系统 Java 不是 17/21，显式指定 Android Studio 的 JBR
$env:JAVA_HOME = "C:\Users\lenovo\.jdks\jbr-21.0.11"
$env:ANDROID_HOME = "C:\Users\lenovo\AppData\Local\Android\Sdk"

.\gradlew.bat :app:assembleDebug
```

APK 输出：

```text
app\build\outputs\apk\debug\app-debug.apk
```

## 运行

### 模拟器

Android Studio 的 Device Manager 里创建/启动一个 API 35+ 的 AVD，或命令行：

```powershell
& "$env:ANDROID_HOME\emulator\emulator.exe" -avd Medium_Phone_API_37.0
```

然后安装并启动：

```powershell
adb install -r app\build\outputs\apk\debug\app-debug.apk
adb shell am start -n com.mindflow.app/.MainActivity
```

### 真机（推荐用于通知演示）

1. 手机开启开发者选项与 USB 调试，连接电脑。
2. `adb devices` 确认识别到设备。
3. 重复上面的 `adb install` 与 `am start` 命令。
4. 首次启动授予通知运行时权限（Android 13+）。

## 开启通知监听

在 App 的「事件中心」或「设备管理」点击「去授权」，进入系统设置手动开启 **MindFlow 通知感知**。也可以直接用 adb：

```powershell
adb shell cmd notification allow_listener com.mindflow.app/com.mindflow.app.service.MindFlowNotificationListener
```

默认白名单：钉钉（`com.alibaba.android.rimet`）与 GitHub（`com.github.android`）；可在设备页关闭采集或移除应用。

## 重置演示数据

任务执行进度会持久化到 Room。若想重新演示「MF-2041 执行中」的初始状态：

```powershell
adb shell pm clear com.mindflow.app
```

再次启动会重新载入 Mock 数据。

## 配置后端

`app/build.gradle.kts`：

```kotlin
buildConfigField("String", "API_BASE_URL", "\"http://10.0.2.2:8000/\"")
```

- 模拟器访问宿主机使用 `10.0.2.2`；真机请改为局域网地址并确保后端 HTTPS 或配置 `network_security_config.xml`。
- 未连接后端时，Repository 使用 Room 缓存的演示数据，可离线运行。

## 模块

| 层 | 文件 |
| --- | --- |
| 应用入口 | `MainActivity.kt`、`MindFlowApplication.kt` |
| 导航与汉堡抽屉 | `ui/MindFlowApp.kt` |
| 状态与决策 | `ui/MindFlowViewModel.kt` |
| 离线优先仓库 | `data/repository/MindFlowRepository.kt` |
| Room 缓存 | `data/local/MindFlowDatabase.kt` |
| DRF 接口 | `data/remote/MindFlowApi.kt` |
| 通知感知 | `service/MindFlowNotificationListener.kt` |
| 屏幕 | `ui/screens/`（AI 助手、消息、任务、我的、任务详情、记忆、项目、每日总结、连接、审批、执行、交付） |

## 安全与隐私

- 通知监听必须由用户在系统设置中显式授权；应用无法自行开启。
- 仅处理白名单应用；同一通知 key + 内容只处理一次。
- 端侧脱敏：密码 / 验证码 / Token / 8 位以上数字串 / URL 替换为占位符后才进入事件流。
- 任务默认不提交、不推送、不部署；高风险权限开关受策略锁定。
- Room 与 SharedPreferences 被排除在系统备份之外。

## 已验证 / 尚未完成

**已验证：**

- `gradlew.bat :app:assembleDebug` 构建成功。
- 安装到 Android 37 模拟器并启动，欢迎页、AI 助手、消息、任务、我的、任务详情、记忆、项目、每日总结、连接管理均正常显示，欢迎页进入门控（看完两张后才出现进入按钮）、卡片滑动与汉堡抽屉跳转正常，无崩溃。
- 已生成并随仓库提供 Gradle Wrapper。

**尚未完成：**

- 后端接口为契约定义，尚未与 Django 联调。
- 通知监听已开启权限并验证代码路径，尚未用真实钉钉/GitHub 通知完成端到端演示。
- 任务执行进度为本地模拟（每 3.5 秒推进），真实版本应由 Worker 通过 WebSocket 推送。
- 端侧轻量分类模型、语音输入、通知列表分页为 P1/P2，未纳入本骨架。
