# 模块：外部消息与 DWS Android 同步

> 状态：开发中（后端 API + Android 数据层 + 真实 DWS Runtime 桥已实现；真实钉钉采集/SafeChat/前台服务未验收）
> 优先级：P0
> 最后更新：2026-12-15（M7.1）
> 相关：[API §10](../api/API_CONVENTIONS.md) · [数据库 §5.3–5.5](../database/DATABASE.md) · [平台接入](../architecture/INTEGRATIONS.md) · [ADR-0009](../decisions/0009-dws-as-dingtalk-collection-core.md) · [Spike 报告](../development/DWS_ANDROID_SPIKE_REPORT.md) · [迁移报告](../integrations/DWS_ANDROID_MIGRATION_REPORT.md) · [架构](../integrations/DWS_ANDROID_ARCHITECTURE.md)

## 1. 模块目标

统一接收 Android DWS、Android 通知、系统分享上报的外部消息，完成用户隔离、幂等去重、持久化、列表/详情与同步状态记录；Android 侧完成 DWS Adapter seam、Room 缓存、Outbox、上传与页面。

## 2. 后端实现

- 模型：`MessageSource`、`ExternalMessage`、`MessageSyncRecord`（`backend/apps/external_messages/models.py`）。
- 迁移：`external_messages.0001_initial`。
- API：
  - `POST /api/v1/messages/ingest`：批量上报，逐条 `created/duplicate/rejected`。
  - `GET /api/v1/messages/`：列表/筛选/分页。
  - `GET /api/v1/messages/{id}`：详情。
  - `POST/GET /api/v1/messages/sync-records`、`GET /api/v1/messages/sync-records/{id}`：同步状态。
  - `GET /api/v1/messages/insights`、`POST /api/v1/messages/insights/{id}/confirm|ignore`：AI 候选的列出/确认/忽略。
- AI 理解：`apps/external_messages/analysis.py` + 管理命令 `process_external_messages`；候选默认 `pending`，确认后才创建 `suggested` 任务或 `ai_inferred` 记忆。
- 去重：`(source, external_id)` 唯一（未删除）+ `(user, client_message_id)` 唯一；竞争冲突回退查询。
- 隔离：所有查询按当前用户；跨用户 404 `MESSAGE_NOT_FOUND` / `SYNC_NOT_FOUND`。
- 字段：`conversation_type`、`attachments`（JSON 元数据）、`content_type`（text/image/file/link/rich/unsupported）、`metadata`。

## 3. Android 实现

- `data/dws/`：`DwsGateway` 稳定接口、`NativeDwsGateway`（真实 DWS 桥，`libdwsbridge.so`）、`MockDwsGateway`（桥缺失回退）、`DwsGatewayFactory`。
- Room：`dws_conversations`、`dws_messages`、`dws_cursors`、`dws_outbox`、`dws_account`；数据库版本 2 + `MIGRATION_1_2`。
- 同步仓库：`DwsSyncRepository`（历史分页/游标/去重、实时订阅、Outbox、上传、同步记录上报、AI 候选加载/确认/忽略）。
- 上传：`MessageApi.ingest`；WorkManager `DwsUploadWorker` 每 15 分钟重试 Outbox。
- 实时：`NativeDwsGateway.subscribe` 使用桥 `subscribe`（NDJSON 长连接）；`DwsStreamForegroundService` 以前台服务承载实时订阅，ViewModel 通过 `startForegroundService` 启停。
- UI：`DwsSyncScreen`（连接状态、会话开关、历史同步、实时开始/停止、Outbox 计数、AI 候选采纳/忽略、最近消息）；路由 `dws`。
- 凭证：沿用 `TokenStore`（Android Keystore AES/GCM），钉钉 token 不上传后端。

## 4. 测试

- 后端：`tests/test_messages.py` 9 项、`tests/test_message_analysis.py` 7 项通过（ingest/幂等/逐条拒绝/隔离/筛选/同步记录/候选幂等/任务 API）；全量 172 passed。
- Android：`DwsMapperTest`、`MockDwsGatewayTest` 通过；`assembleDebug` 与 `testDebugUnitTest` 通过（JDK 21 / Gradle 8.14.5；wrapper 指向的 `D:/MindFlow-cache` 在本机缺失，构建使用本地缓存分发）。
- 真机：vivo V2196A / Android 15，真实 DWS Runtime 桥运行并显示 `Native DWS vdev / 未登录`；真实钉钉历史/Stream 因无授权 BLOCKED。早期 Mock 上传仅用于验证管道，当前代码已禁止 Mock 上传。前台服务/AI 候选 UI 已编译，但最新 APK 因 vivo 安装器限制未能重装真机验证。

## 5. 已知问题 / 未验收

- **真实 DWS**：真实授权、35 个会话列表、单聊历史 37 条同步上传、实时连接建立/前台服务监听与停止已真机验证；实时新消息事件到达入库、锁屏/Doze/OEM 长连接未验证。
- **SafeChat**：Android stub，加密消息正文不可读；fail-closed。
- **JNI/AAR**：未安装 NDK/gomobile，未验证。
- **前台服务**：`DwsStreamForegroundService` 已真机验证启动/监听通知/停止；锁屏、Doze、OEM 后台限制与断网恢复未验证。
- **附件**：仅元数据，未实现二进制下载/存储。
- **App 内完整 CLI**：只验证了 Go 探针/进程 IPC，完整 CLI 未在 App 沙箱运行。
- 开发库未执行迁移；测试使用隔离 DB。


## 6. M7 上下文分析联动（2026-12-15）

- `ExternalMessage` 新增 `sent_at/is_edited/edited_at/is_recalled/recalled_at/filter_reason`；重复上报编辑/撤回会更新状态并重新排队分析，原文不被 AI 预处理覆盖。
- 消息入库后自动创建/更新 `ConversationContext` 并排队 `AnalysisRun`（不调用 LLM、不阻塞采集）；由 `python manage.py process_analysis_runs --once|--loop` 异步处理。
- 新增 `/messages/analysis-runs*`、`/messages/analysis-status`、`/messages/analysis-contexts*`、`/messages/intelligence/*`、`/messages/task-candidates*`、`/messages/feedback` API；详见 [API §17](../api/API_CONVENTIONS.md#17-m7-ai-上下文智能接口) 与 [ai-intelligence.md](ai-intelligence.md)。
- 过滤只更新 `ai_status=skipped` + `filter_reason`，不删除原始消息；用户可排除会话分析并恢复。


---

## 7. M7.1 联调与检索质量（2026-12-15）

- DeepSeek Provider 修复与 17 项异常测试；真实 16 场景评估在隔离库完成（见 M7.1 报告）。
- 检索增强：上下文窗口/摘要加入检索 query；停用词与最低相关性阈值；未完成任务作为上下文保留；基准 Recall@3=0.75、Precision@3=0.6875、无关命中 0。
- 真机 DWS 观察到 Native DWS 会话与 Outbox 自动上报 1 个会话 50 条到隔离库并创建 pending AnalysisRun；未对真实聊天调用 DeepSeek，隔离库已删除；完整真实钉钉 AI 端到端 BLOCKED。
- OpenAPI 快照重新生成并通过 `openapi_snapshot --check`；Gradle Wrapper 改用官方 URL。
