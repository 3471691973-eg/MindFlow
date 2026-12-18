# MindFlow M7.3 最终验收报告：真实业务验收与发布候选版本准备

> 日期：2026-12-15
> 阶段：M7.3
> 代码基线：`main` @ `7deba2b` + 未提交工作区修改（M7/M7.1/M7.2/M7.3）
> 本阶段未 commit、未 push、未创建正式 Release/Git tag、未发布生产版本、未执行开发库迁移。

---

## A. 总体结论

**CONDITIONAL PASS**

- 代码质量、权限边界自动化与并发加固、后端/Android 全量回归、OpenAPI/迁移检查、Debug/Release 构建、APK 静态检查、迁移只读审查与部署准备均已完成并留有证据。
- **未达到 PASS 的外部阻塞项**：真实钉钉业务 E2E（无用户明确指定的测试会话及真实消息发送 DeepSeek 授权，禁止自动授权）、真机新版升级验证（设备端拒绝安装权限 `INSTALL_FAILED_ABORTED: User rejected permissions`）。
- **需用户批准/操作**：开发库 8 项迁移未执行、正式签名密钥与真实 HTTPS API 域名未提供、目标服务器未实测。
- 严格区分：合成/Fake/自动化/Robolectric JVM 渲染通过，不等于真实钉钉 E2E、真机新版本或正式发布通过。

---

## B. 各工作包结果

| 工作包 | 结果 | 证据 |
| --- | --- | --- |
| G1 环境准备 | **PASS（自动化环境就绪；真实 E2E 授权条件缺失）** | [M7_3_ENVIRONMENT_READINESS_REPORT.md](../integrations/M7_3_ENVIRONMENT_READINESS_REPORT.md)：Git/版本/JDK/Gradle/SDK/设备/后端环境检查；`.env` 存在且 DeepSeek Key 已配置（仅布尔，不输出）；开发库只读预检；链路真实性核对；Qdrant/BGE 默认关闭且未运行 |
| G2 真实钉钉 E2E | **BLOCKED** | [M7_3_REAL_DINGTALK_E2E_REPORT.md](../integrations/M7_3_REAL_DINGTALK_E2E_REPORT.md)：无用户指定测试会话/时间范围/上传与真实消息发送 DeepSeek 批准；未自动授权、未扫描其他会话、未发送真实聊天给 DeepSeek；指标全部 N/A |
| G3 权限边界 | **PASS（SECURITY_VERIFIED，自动化与隔离 PostgreSQL）** | [M7_3_AUTHORIZATION_SECURITY_REPORT.md](../integrations/M7_3_AUTHORIZATION_SECURITY_REPORT.md)：发现并修复 ingest/scheduler/pipeline 并发检查锁窗口；后端 23 项授权/权限测试（新增 14，含行锁并发测试）全通过；Android 新增 7 项 Repository 权限/重试/重启测试全通过；审计快照增加有效权限且无正文 |
| G4 Android 真机与发布候选 | **PARTIAL / 真机 BLOCKED** | [M7_3_ANDROID_RELEASE_CANDIDATE_REPORT.md](M7_3_ANDROID_RELEASE_CANDIDATE_REPORT.md)：Debug/Release 构建成功；R8 开启；Release 禁明文/HTTPS 强制/未签名（明确标记）；APK 结构/ABI/签名/调试残留检查完成；真机覆盖安装被用户拒绝 `INSTALL_FAILED_ABORTED`，未卸载/未清数据/未绕过；新版本真机项 BLOCKED |
| G5 数据库与部署检查 | **PASS（只读审查/部署准备；迁移未执行）** | [M7_3_BACKEND_DEPLOYMENT_READINESS_REPORT.md](../deployment/M7_3_BACKEND_DEPLOYMENT_READINESS_REPORT.md)：开发库 37 applied / 8 pending / 无分叉；8 项逐项审查无破坏性操作；`migrate --plan` 实际顺序；备份/演练/失败/回滚方案；生产配置 fail-fast、安全项、4C4GB 资源评估；未连接生产库/未改生产配置 |
| G6 全量回归与交付 | **PASS（自动化回归与文档）** | 后端 243 passed；check / makemigrations --check / openapi snapshot check（0 errors/9 warnings）通过；Android 46 tests / assembleDebug / assembleRelease 通过；Release Notes 与报告完成；未 commit/push |

---

## C. 测试统计

| 类别 | 数量/结果 | 说明 |
| --- | --- | --- |
| Backend 测试（`pytest`） | **243 passed，0 failed** | 含 M7.2/M7.3 授权/权限测试 23 项（M7.3 新增 14 项：权限组合矩阵 8、活跃状态撤销 3、暂停/恢复 1、并发行锁 2）；隔离 PostgreSQL 测试库 |
| Backend 静态检查 | check 通过；makemigrations No changes；OpenAPI 0 errors / 9 warnings 且 up to date | 未改 API 契约；审计快照为内部 JSON 字段 |
| Android JVM/单元测试（非 UI） | **25 passed** | 7 Repository 权限边界/重启测试（M7.3 新增）+ 3 AuthorizationFormat + 5 DtoSerialization + 4 WorkbenchDto + 3 DwsMapper + 3 MockDwsGateway |
| Android Compose UI 测试 | **21 passed** | Robolectric + Compose UI Test（JVM 渲染，非真机/非 Instrumented） |
| Android 测试合计 | **46 passed，0 failed** | `./gradlew testDebugUnitTest` |
| Android 构建 | Debug 成功；Release 成功（未签名） | `assembleDebug`、`assembleRelease`；lintVitalRelease 通过；Release R8 有非致命 Kotlin metadata 警告 |
| DeepSeek 合成评估 | 本阶段 **0 次新调用**；历史 M7.2 真实 DeepSeek 合成 23 场景评估通过 | 历史指标：23/23 Schema 1.0、召回 15/15、拆分/合并/多负责人 1.0、重复 0、平均延迟 1532.8ms / 平均 3353.3 tokens；属合成评测，非真实钉钉数据（M7.3 未重复付费调用） |
| 真实 DeepSeek 测试（真实用户数据） | **0（BLOCKED）** | 无本次真实消息发送授权；未调用 |
| 真实 DWS 测试（真实会话采集） | **0（BLOCKED）** | 未授权测试会话；未触发真实同步/采集；未自动授权 |
| 真实端到端测试 | **0（BLOCKED）** | 无真实数据 E2E；不将合成/自动化描述为真实闭环 |
| 真机测试 | **本阶段新版本 0（BLOCKED）** | 升级安装被设备拒绝 `INSTALL_FAILED_ABORTED: User rejected permissions`；原版本 0.9.3 及数据保留；历史 M7.1 旧版真机验证可追溯但不等同于本 RC |
| Release 构建 | **1 成功（未签名）** | `app-release-unsigned.apk`（R8、禁明文、HTTPS 强制；API 为占位地址；未配置正式签名） |
| 隔离数据库迁移 | 历史 M7/M7.2 隔离前向/回滚/重迁通过；本阶段只读预检 | 开发库未迁移；无新隔离库残留 |

> 说明：历史 M7.2 真实 DeepSeek 合成评估平均延迟为 1532.8ms；本阶段未重新调用真实 DeepSeek。

---

## D. 关键阻塞

| 分类 | 阻塞项 | 说明/所需操作 |
| --- | --- | --- |
| **代码导致** | 无已知 P0/P1 代码阻塞 | 本轮发现并修复并发权限锁窗口；全量测试通过。已知 P2 风险：DWS keychain 未 Keystore 包裹；R8 Release 运行时未真机验证；跨 ABI 仅 arm64 含 DWS 桥（明确回退 Mock） |
| **设备权限导致** | 真机升级安装失败 `INSTALL_FAILED_ABORTED: User rejected permissions` | 设备用户拒绝系统安装确认；未卸载、未清数据、未绕过安全机制；原版本与数据保留；需设备空闲时用户手动确认安装后重试真机验收 |
| **外部服务导致** | Qdrant/BGE 本机未运行；目标服务器/Redis/域名未提供 | 默认关闭向量不影响 M7.3 自动化；部署需 Redis、HTTPS 证书、目标服务器实测；非代码失败 |
| **需要用户授权** | 真实钉钉 E2E BLOCKED | 需用户明确指定 1 个测试会话、时间范围/少量消息数量、允许上传隔离后端、明确批准本次真实消息发送 DeepSeek；禁止自动授权/禁止全量同步/禁止发送真实 chat 给模型 |
| **需要用户批准/手动操作** | 开发数据库 8 项迁移未执行 | 需用户批准备份后迁移；本阶段只读预检与方案已备；未修改开发库/生产库 |
| **需要用户批准/手动操作** | 正式签名密钥与真实 HTTPS API 域名缺失 | Release 为未签名 APK，API Base URL 为不可解析占位 `https://api.mindflow.invalid/api/v1/`；需用户管理签名密钥并提供真实域名后重新构建/签名/真机验证 |
| **需要后续开发/部署** | 生产运维完善与观测 | 无 systemd/容器部署文件、无 Redis 部署验证、无集中日志/错误监控（Sentry 等）、无自动备份 cron、无连接池/压测；按部署报告补齐 |
| **需要后续开发** | DWS keychain Keystore 加固、真机/Instrumented 测试、R8 Release 运行时验证、消息级向量索引评估 | 已记录为 P2；不阻断本轮自动化验收 |

---

## E. 发布建议

- **是否可以作为内部测试版本**：**可以（有条件）** — Debug APK（`app-debug.apk`，`0.9.3-rc.1` code2）已构建且自动化 46 项/后端 243 项通过；但真机新版本升级仍需用户在设备上允许安装，未完成安装前只能在开发/自动化环境作为内部候选，不得称为真机通过。
- **是否可以作为发布候选版本**：**暂不可对外作为已验收 RC** — Release 构建成功但**未签名**、API 为占位地址、R8 运行时未真机验证、真实钉钉 E2E 与真机验证 BLOCKED。待用户批准签名/域名并在真机验证后可升级为正式 RC。
- **是否可以进入正式发布流程**：**不可以**。缺少正式签名、真实 HTTPS API 地址、真实 E2E 授权验证、开发库迁移批准与 deploy 环境实测；需完成 Release Notes 中发布前检查清单。
- **是否还存在影响真实用户使用的关键问题**：本轮未发现新的 P0/P1 代码缺陷；但**未验证**真实钉钉业务闭环与设备新版本运行，且 Release 包签名/地址未就绪，因此当前不具备正式发布/真实用户使用条件。核心授权机制、并发阻断、回滚不删数据、默认未授权等安全行为已由隔离自动化验证。

---

## 附：本阶段主要修改

- 后端加固：`backend/apps/external_messages/m7/authorization.py`（行锁检查 + 审计有效权限快照）、`m7/scheduler.py`、`m7/pipeline.py`、`services.py`（事务内锁定校验）；`backend/tests/test_m7_2_authorization.py` 新增 14 项测试（共 23 项）。
- Android：`android/app/src/test/java/com/mindflow/app/data/repository/DwsSyncRepositoryPermissionTest.kt`（新增 7 项 Repository 权限/重启测试）；`android/app/build.gradle.kts`（RC 版本、Release R8、debug/release API URL 分离与 HTTPS 校验）；`android/app/src/main/res/xml/network_security_config.xml`（严格禁明文）与 `src/debug/res/xml/network_security_config.xml`（本地明文例外）。
- 文档：`docs/integrations/M7_3_ENVIRONMENT_READINESS_REPORT.md`、`M7_3_REAL_DINGTALK_E2E_REPORT.md`、`M7_3_AUTHORIZATION_SECURITY_REPORT.md`；`docs/deployment/M7_3_BACKEND_DEPLOYMENT_READINESS_REPORT.md`；`docs/release/M7_3_ANDROID_RELEASE_CANDIDATE_REPORT.md`、`M7_3_RELEASE_NOTES.md`、`M7_3_FINAL_ACCEPTANCE_REPORT.md`；更新 `docs/README.md`、`docs/development/ANDROID.md`、`docs/architecture/CONVERSATION_AUTHORIZATION.md`、`docs/modules/INDEX.md`、`docs/modules/conversation-authorization.md`、`CLAUDE.md`、`AGENTS.md`、Agent Memory。
- 未修改：开发数据库（未 migrate）、生产配置/服务器、用户本地签名/密钥、设备 App 数据/DWS 登录；未 commit/push/tag。

## 附：Git 工作区状态

- 分支 `main`，HEAD `7deba2b`；工作区保留既有 M7/M7.1/M7.2 未提交修改及本轮 M7.3 修改/新增文件（均未提交、未推送）。未创建发布 tag。构建产物（`*.apk`）由 `.gitignore` 忽略，保留在本机构建目录。
