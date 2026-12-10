# 模块：工程骨架（M0）

> 状态：已测试（后端 6 测试 + Android 13 测试；iQOO Neo6 真机启动、五页面、健康检查通过；等待用户验收）
> 优先级：P0
> 负责人：项目所有者 + AI Agent
> 最后更新：2026-12-10
> 相关：[总体架构](../architecture/OVERVIEW.md) · [API 契约](../api/API_CONVENTIONS.md) · [Android 规范](../development/ANDROID.md) · [后端规范](../development/BACKEND.md)

---

## 1. 模块目标

建立 Android 与 Django 两个可独立构建/运行的工程，打通最小健康检查链路，为后续认证、消息、AI、任务、记忆模块提供稳定地基。

## 2. 功能范围

### 2.1 包含

- Android：Compose + Navigation + Hilt + Retrofit/OkHttp + Room + 五个基础页面、统一网络封装、开发/生产 Base URL、基础单元测试。
- 后端：Django + DRF、环境变量、开发/生产设置、`/api/v1/`、统一异常、健康检查、日志、PostgreSQL、Redis 配置入口、OpenAPI、基础测试。
- 联调：Android 首页按钮请求 `GET /api/v1/health/`，展示成功/连接失败/服务不可用。

### 2.2 不包含

- 登录/注册、消息采集、AI 对话、任务、记忆等业务功能。
- 复杂业务表、真实 DeepSeek/钉钉/飞书调用、生产部署。
- 通知监听、系统分享、后台同步（后续模块）。

## 3. 依赖关系

| 方向 | 对象 | 说明 |
| --- | --- | --- |
| 上游 | 无 | 项目起点 |
| 下游 | M1 认证、M2 对话、M3 消息 | 均依赖本骨架 |
| 外部 | PostgreSQL 16、Android SDK 36、JDK 21、Python 3.11 | 本地验证环境 |

## 4. 数据模型

仅创建最小自定义用户表 `users`，确保首次 migration 即使用自定义 User，避免后续切换成本。

不创建消息、任务、记忆、AI 等业务表。

## 5. API 接口

| 方法 | 路径 | 用途 | 状态 |
| --- | --- | --- | --- |
| GET | `/api/v1/health/` | 服务状态、版本、环境、数据库状态 | 已实现并验证 |
| GET | `/api/schema/` | OpenAPI 3.0.3 | 已验证 |
| GET | `/api/docs/` | Swagger UI | 已验证 |

机器可读快照：[docs/api/openapi.yaml](../api/openapi.yaml)。

## 6. 核心业务流程

```mermaid
sequenceDiagram
  participant U as 用户
  participant A as Android 首页
  participant B as Django
  participant D as PostgreSQL

  U->>A: 点击“检查后端连接”
  A->>B: GET /api/v1/health/
  B->>D: SELECT 1
  D-->>B: ok
  B-->>A: 200 {status, version, environment, database}
  A-->>U: 连接成功 / 服务不可用 / 连接失败
```

Android 映射：

- `status=ok` 且 `database=ok` → 连接成功。
- `status=degraded` 或 HTTP 5xx → 服务不可用。
- 网络异常/超时 → 连接失败。

## 7. 异常处理

| 场景 | 行为 |
| --- | --- |
| 数据库不可用 | 健康接口仍返回 200，`status=degraded`，`database=unavailable`；Android 显示“服务不可用” |
| 后端不可达 | Android 显示“连接失败”，不崩溃 |
| 响应格式异常 | Android 映射为“响应格式无法解析” |
| 未捕获 API 异常 | 统一 `{"error": {code, message, details, request_id}}`，不泄露堆栈 |

## 8. 安全要求

- Android 仅声明 `INTERNET`；Debug 允许明文，Release 禁止明文。
- 未在 Android 中放置任何 DeepSeek/平台密钥。
- `.env` 不入库；`.env.example` 仅占位值。
- 日志不输出请求/响应正文；Android 网络日志仅 BASIC。
- 跨用户查询规则从骨架阶段建立（后续认证模块实现）。

## 9. 测试用例

| 编号 | 类型 | 内容 | 结果 |
| --- | --- | --- | --- |
| TC-01 | 后端单元/API | 健康接口返回 200、版本、数据库 ok、request id | 通过 |
| TC-02 | 后端单元/API | 客户端合法 `X-Request-Id` 回显 | 通过 |
| TC-03 | 后端单元/API | OpenAPI schema 可访问 | 通过 |
| TC-04 | 后端单元 | 自定义用户邮箱规范化与密码哈希 | 通过 |
| TC-05 | 后端单元 | 超级用户标志 | 通过 |
| TC-13 | 后端 API | 405 使用统一错误 envelope + request id | 通过 |
| TC-06 | Android 单元 | 健康成功 → Success | 通过 |
| TC-07 | Android 单元 | degraded → ServiceUnavailable | 通过 |
| TC-08 | Android 单元 | 网络失败 → ConnectionFailed | 通过 |
| TC-09 | Android 构建 | `assembleDebug` | 通过（app-debug.apk，约 13 MB） |
| TC-10 | 真机启动 | iQOO Neo6（Android 15）安装、启动、五页面切换 | 通过 |
| TC-11 | 真机联调 | USB `adb reverse` + App 内健康检查 | 通过（连接成功 / 数据库 ok） |
| TC-12 | JVM 集成 | Android Retrofit/Json 栈请求真实后端健康接口 | 通过（非模拟器） |
| TC-14 | JVM 渲染 | 五页面 Compose 渲染截图 | 通过（Robolectric，非模拟器） |

后端实际执行：`.venv/Scripts/python.exe -m pytest` → **6 passed**。
Android 实际执行：`./gradlew :app:testDebugUnitTest -PmindflowIntegration=1` → **13 passed**（HomeViewModel 4 + ApiErrorMapper 3 + 真实后端集成 1 + 页面渲染 5）。
页面预览：[docs/screenshots/preview/index.html](../screenshots/preview/index.html)。
APK：`aapt2 dump badging` 确认包名 `com.mindflow.app`、`INTERNET` 权限、启动 Activity `com.mindflow.app.MainActivity`。

## 10. 实际实现情况

- Android 版本：AGP 8.13.2、Gradle 8.14.5、Kotlin 2.2.21、Compose BOM 2026.06.01、compileSdk/targetSdk 36、minSdk 26。
- 后端：Python 3.11.9、Django 5.2.20、DRF 3.18.3、simplejwt 5.5.1、drf-spectacular 0.30.0、psycopg 3.3.10。
- 本地数据库：由于 Docker Desktop 服务需要管理员权限且无法启动，验证时改用**便携版 PostgreSQL 16.16 二进制**（放在仓库外，不随代码分发）；生产仍以 PostgreSQL 16 为准。
- 本地 `.env` 使用随机开发密钥，已 gitignore；不包含真实第三方凭证。
- 五页面 JVM 预览：[docs/screenshots/preview/index.html](../screenshots/preview/index.html)（Robolectric 渲染）。
- 真机截图：[docs/screenshots/device/contact-sheet.png](../screenshots/device/contact-sheet.png)（iQOO Neo6 / Android 15；部分帧可能处于切换动画）。
- 截图对应测试：`app/src/test/java/com/mindflow/app/screenshot/ScreenshotTest.kt`。
- 真机验证使用 `app-debug-usb.apk`（`API_BASE_URL=http://127.0.0.1:8000/api/v1/`）+ `adb reverse tcp:8000 tcp:8000`。

## 11. 已知问题

| 问题 | 影响 | 临时处理 | 计划 |
| --- | --- | --- | --- |
| Docker 服务无法启动 | 无法用容器跑 PostgreSQL | 使用便携版 PostgreSQL 16.16 完成验证 | 部署阶段改用 Linux/容器 |
| Android 模拟器镜像未安装 | 模拟器路径未验证 | 已用 iQOO Neo6 真机完成启动/五页面/健康检查；构建与 13 个测试通过 | 需要模拟器时再安装 API 36 镜像 |
| Release 未开启 R8 | 发布包未加固 | 骨架阶段关闭 | 发布前开启并验证 |
| Gradle distribution 使用华为镜像 | 海外环境可能不适用 | 当前网络环境使用镜像 | 可改回官方地址并预置缓存 |
| 平台能力未验证 | 钉钉/飞书消息读取未知 | 不在本模块范围 | M7 单独验证 |

## 12. 后续待办

- [ ] 完成 Android 构建并记录结果。
- [ ] 安装/启动模拟器，验证五个页面与健康检查联调。
- [ ] 更新模块状态与 README 已验证状态。
- [ ] 进入 M1 认证模块。

## 13. 平台验证记录

本模块不涉及钉钉/飞书真实 API；Android 通知/分享也尚未实现，无需平台能力记录。

## 14. 变更记录

| 日期 | 变更 | 作者 | 验证 |
| --- | --- | --- | --- |
| 2026-12-10 | 初始化 Android/Django 骨架与健康联调 | AI Agent | 后端 6 测试、Android 构建 + 13 测试通过；iQOO Neo6 真机启动/五页面/健康检查通过 |
