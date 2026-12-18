# M7.3 环境准备与现状核对报告（G1）

> 日期：2026-12-15
> 结论：**自动化与隔离测试环境就绪；真实钉钉 E2E 因未获得用户对测试会话的明示授权而 BLOCKED；Qdrant/BGE 未运行（默认关闭，本阶段不需要）。**

## 1. Git 与版本现状

| 项 | 实际值 |
| --- | --- |
| 分支 | `main` |
| 当前 commit | `7deba2b`（Merge branch 'main' ...） |
| 工作区状态 | 含 M7/M7.1/M7.2 及本轮 M7.3 大量未提交修改（`git status --short` 约 86+ 项）；用户原有未提交修改全部保留，本轮不 commit/push |
| 后端 APP_VERSION | 当前开发 `.env` 下 `0.1.0`（`/health/` 读取该值；发布部署需配置真实 `APP_VERSION`） |
| Android versionName / versionCode | 构建配置已准备为发布候选 `0.9.3-rc.1` / `2`（原值 `0.9.3` / `1`；语义化预发布沿用既有版本基线，不降级为 0.7.x） |
| Gradle | 8.14.5（官方 Wrapper URL：`https://services.gradle.org/distributions/gradle-8.14.5-bin.zip`） |
| JDK | OpenJDK 21.0.9 LTS（Microsoft build） |
| Android SDK | compileSdk 36；设备平台 android-35 / android-36；build-tools 34.0.0 / 35.0.0 / 36.0.0 |
| minSdk / targetSdk | 26 / 35 |

## 2. 后端环境

| 项 | 检查命令/方式 | 实际结果 |
| --- | --- | --- |
| Python | `.venv/Scripts/python.exe --version` | 3.11.9 |
| Django / DRF | 导入版本 | Django 5.2.20 / DRF 3.18.3 |
| 数据库 | Django settings + `migration_preflight` | PostgreSQL，`127.0.0.1:5432`，库名 `mindflow`（报告不含凭据） |
| 开发库迁移状态 | `manage.py migration_preflight`（只读） | 已应用 37；待迁移 8（见 G5 报告）；**本阶段未执行迁移** |
| `.env` | 文件存在性检查 | 存在（未输出任何值）；`DEEPSEEK_API_KEY` 已配置（布尔检查为 True，未输出） |
| AI Provider | settings 读取 | `AI_PROVIDER=deepseek`，`DEEPSEEK_MODEL=deepseek-chat`；本阶段未发起真实 DeepSeek 付费调用（真实数据 E2E BLOCKED；M7.2 已验证合成评估） |
| 向量检索 | settings / 端口探测 | `MEMORY_VECTOR_ENABLED=False`；127.0.0.1:6333（Qdrant）与 127.0.0.1:8123（BGE Embedding）当前未监听；不影响 M7.3 默认关键词检索与授权测试 |
| Django 检查 | `python manage.py check` | `System check identified no issues (0 silenced).` |
| 全量后端测试 | `pytest -q` | 243 passed（见 G6；本轮新增 14 项授权/权限测试） |
| 测试隔离 | `pytest.ini`/settings test | 使用隔离 PostgreSQL 测试库；未连接真实生产库；测试结束后清理本轮创建的隔离数据库 |

说明：G1 执行时未启动常驻开发后端（避免真实设备旧客户端连接开发库造成非预期上传）。健康检查与 API 启动路径由 `tests/test_health.py` 等自动化测试验证；如需 HTTP 烟雾，可在隔离数据库上启动后验证 `/api/v1/health/`。

## 3. Android / 设备环境

| 项 | 实际值 |
| --- | --- |
| 设备 | vivo V2196A（PD2196），Android 15 / API 35，序列号脱敏；ADB 在线 |
| 当前已安装 App | `com.mindflow.app` versionName `0.9.3`，versionCode `1`，DEBUGGABLE，调试签名（M7.1 安装；保留数据） |
| 设备状态（检查时） | 屏幕通知栏/钉钉主界面处于前台；遵循不干扰用户、不卸载、不清数据原则，安装升级需用户在设备端确认 |
| DWS 原生桥 | `android/app/src/main/jniLibs/arm64-v8a/libdwsbridge.so`（约 51 MB，SHA-256 `9e00ada3800b0004225e91081675af9740426014703c246ec6da7fd1a8f534c1`）；Native DWS 真实桥（非 Mock） |
| Mock 用途 | `MockDwsGateway` 仅用于单元测试/桥不可用时的显式 Mock 模式；UI 自动化测试使用普通 `Application` 与合成状态，不声称真实钉钉 |
| Room | `mindflow.db` version 4；已注册 `MIGRATION_1_2/2_3/3_4`；无破坏性迁移回退 |
| 测试依赖 | Robolectric 4.18.1 + Compose UI Test 1.11.4 + AndroidX Test 均为 test 依赖（不进入 APK 运行时） |

## 4. 业务链路真实性核对

```text
DingTalk
  ↓ 真实钉钉 App（设备已登录；本阶段未采集真实会话）
Android DWS Bridge
  ↓ NativeDwsGateway -> libdwsbridge.so（真实 native 进程桥，arm64；无 Mock 冒充）
Android Message Collection
  ↓ DwsSyncRepository.syncHistory / startRealtime（真实实现，采集前权限校验）
Conversation Authorization
  ↓ 后端 ConversationAuthorization（权威）+ Android Room 镜像（真实实现）
Android Room / Outbox
  ↓ Room v4 + DwsOutbox（真实持久化；blocked 状态；上传前逐条重检）
Backend Message Ingestion
  ↓ services.ingest_item（事务内行锁重检上限权限；真实实现）
Backend Authorization Check
  ↓ is_upload_allowed / lock_upload_allowed（真实实现）
Analysis Scheduler
  ↓ schedule_for_message/schedule_analysis/schedule_run_for_context（事务内行锁重检 AI 权限）
DeepSeek Provider
  ↓ apps/ai/llm/deepseek.py（真实 HTTP Provider，仅服务端持有 Key；自动化测试用 FakeLLMClient，评估用真实 DeepSeek）
Analysis Result
  ↓ Schema 校验/证据校验/确定性置信度（真实实现）
Evidence Association
  ↓ EvidenceReference（真实消息外键校验，角色 primary/supporting/context）
Task Candidate
  ↓ TaskCandidate（真实实现，用户确认前保持 pending）
User Review / Confirmation
  ↓ accept/edit/ignore API + Android 工作台（真实接口；UI 自动化覆盖；真机新版本待安装确认）
```

| 环节 | 真实性 | 本阶段验证状态 |
| --- | --- | --- |
| Android 采集/权限/Outbox | 真实实现（非 Mock） | Repository 自动化 7 项通过；真机新 APK 待安装 |
| 后端授权/ingest/AnalysisRun/候选/任务 | 真实实现 | 后端 243 项通过（含行锁并发测试） |
| DeepSeek 调用 | 真实 Provider；测试 Fake | M7.2 真实 DeepSeek 合成 23 场景通过；本阶段真实数据 E2E BLOCKED |
| 真实钉钉采集→DeepSeek | 真实 DWS 桥已打包 | 未执行（无用户指定测试会话授权）→ BLOCKED |

## 5. 环境问题与阻塞

1. **BLOCKED（需用户授权）**：未指定真实钉钉测试会话/消息时间范围，未批准本次真实消息上传及发送 DeepSeek；不得自动授权。
2. **BLOCKED（需用户设备确认）**：真机升级安装保留数据，需要设备端确认；本轮不绕过安全机制。
3. **需用户批准**：开发数据库 8 项 pending migrations 未执行；发布需用户管理正式签名密钥与真实 HTTPS API 域名。
4. **风险/注意**：Qdrant/BGE 未运行且默认关闭；生产 4C4GB 资源未实测；开发 `.env` `APP_VERSION` 仍为 0.1.0。

## 6. 结论

具备继续执行隔离自动化测试、Release 构建与静态检查、G3 权限专项、G5 迁移只读审查的条件；G2 真实业务闭环与真机安装验证因外部授权/设备确认条件保持 BLOCKED。
