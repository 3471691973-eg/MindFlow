# MindFlow Android 0.9.3-rc.1 Release Notes（M7.3 发布候选）

> 日期：2026-12-15
> 状态：**内部发布候选（未签名 Release 构建；真机升级验证 BLOCKED）**，不进入正式发布。

## 版本信息

- versionName：`0.9.3-rc.1`
- versionCode：`2`
- applicationId：`com.mindflow.app`
- minSdk：26；targetSdk：35；compileSdk：36
- 构建工具：Gradle 8.14.5（官方 Wrapper）、JDK 21.0.9、AGP 8.13.2、Kotlin 2.4.21
- 后端：Django 5.2.20 / DRF 3.18.3；后端测试 243 passed

## 本次变更（M7 → M7.3 累积）

- M7：多消息上下文理解、混合证据检索、结构化 Schema/证据校验、任务候选（创建/更新/完成/取消）、项目模型、智能工作台、任务/项目后端统一。
- M7.1：DeepSeek Provider 健壮性（JSON mode、402/4xx 分类、finish_reason/空 choices）、近重复洞察合并、任务证据接口、Android 工作台/任务/项目后端化、OpenAPI 快照。
- M7.2：会话级三层授权（采集/上传/AI，默认未授权）、后端与服务端强制、撤销/暂停取消活跃 AnalysisRun、Android 授权 UI、Outbox 阻断/恢复回填、Prompt v3（任务拆分/合并/去重）、检索同义词/项目别名增强、可观测性 API、迁移预检、Compose UI 自动化 21 项。
- M7.3（本轮）：
  - 后端权限并发加固：ingest/scheduler/pipeline 与授权变更在事务内对授权行加锁（`SELECT FOR UPDATE`），防止检查后并发撤销；审计快照记录有效权限。
  - 新增 14 项后端权限/并发测试（总 243）与 7 项 Android Repository 权限/重启测试（总 46）。
  - Android 版本 `0.9.3-rc.1` (2)；Release 开启 R8（`isMinifyEnabled=true`）；Release 网络安全配置严格禁明文，本地 HTTP 例外仅 debug；Release API 强制 HTTPS（未注入时占位不可解析地址）；Release 未配置正式签名（输出未签名 APK）。
  - 迁移与部署只读审查：开发库 37 applied / 8 pending，未执行迁移；新增部署与 4C/4GB 评估文档；真实钉钉 E2E 仍 BLOCKED（无用户指定授权测试会话）。

## 已知问题与阻塞

- **BLOCKED**：真实钉钉→Android→后端→DeepSeek→任务候选完整 E2E（需用户明确指定测试会话、范围、上传与真实消息发送 DeepSeek 批准；未自动授权）。
- **BLOCKED**：真机覆盖安装被设备拒绝 `INSTALL_FAILED_ABORTED: User rejected permissions`；新版本真机 UI/DWS/登录/离线验证待用户设备确认。
- **未签名/占位地址**：Release APK 未签名、API 为 `https://api.mindflow.invalid/api/v1/` 占位，需用户正式签名密钥与真实 HTTPS 域名后重新构建。
- **未验证**：R8 Release 包运行时（未安装真机）；启用 R8 的序列化/Retrofit 兼容性。
- **未执行**：开发数据库 8 项 pending migrations（需用户批准）。
- 已知 P2：DWS keychain 位于 App 私有目录未 Keystore 包裹；Android 自动化测试为 JVM/Robolectric（非真机/非 Instrumented）；消息级向量索引未引入（固定语料检索达标）；Release 构建 R8 出现 Kotlin metadata 解析警告（非致命）。
- Qdrant/BGE 本机未运行，默认 `MEMORY_VECTOR_ENABLED=false`；生产部署需 Redis/HTTPS/密钥等运维配置（见部署报告）。

## 测试结果摘要

| 测试 | 结果 |
| --- | --- |
| 后端 pytest | 243 passed |
| Django check / makemigrations --check | 通过 / No changes |
| OpenAPI snapshot check | 0 errors / 9 warnings，up to date |
| Android 单元 + UI 测试 | 46 passed（含 21 Compose UI、7 Repository 权限测试） |
| Android assembleDebug | 成功 |
| Android assembleRelease | 成功（未签名、占位 HTTPS、R8 开启） |
| 隔离迁移 | 历史 M7/M7.2 隔离前向/回滚/重迁通过；本轮仅只读预检（未迁移开发库） |
| 真实 DeepSeek | 本阶段未调用真实数据；M7.2 合成 23 场景历史结果 23/23 Schema 1.0（非真实业务 E2E） |
| 真机测试 | 本轮 BLOCKED（升级安装被拒）；历史 M7.1 旧版本真机验证有效但非本 RC |

## 发布前检查清单

- [ ] 用户在设备上确认安装保留数据的 Debug/测试包并完成真机核心流程（登录、DWS Bridge、默认未授权、授权开关、网络异常、重启）
- [ ] 获用户授权完成真实钉钉最小范围 E2E（含撤销/暂停/重试验证，脱敏记录）
- [ ] 用户提供并管理正式签名密钥，重新签名 Release（不生成/不入库密钥）
- [ ] 使用 `-PapiBaseUrl=https://<real-domain>/api/v1/` 重新构建 Release 并网络核验
- [ ] 真机验证 Release（R8）包运行稳定性
- [ ] 用户批准并备份后执行开发库迁移（先克隆库演练）
- [ ] 目标 4C/4GB 服务器部署实测、配置 Redis/HTTPS/密钥/日志轮转/备份与 systemd
- [ ] 重新运行全量回归与 OpenAPI 检查

## 产物 SHA-256

- Debug：`android/app/build/outputs/apk/debug/app-debug.apk` — `23e62d9e6d16dbf4a811e2928b28d4a250d33bbcd6c4d3c6325a1df08e06f334`
- Release（未签名）：`android/app/build/outputs/apk/release/app-release-unsigned.apk` — `8c180c075b33131abd474d5dcc6fc14749ae11088551c9385fac69a647ee4810`
