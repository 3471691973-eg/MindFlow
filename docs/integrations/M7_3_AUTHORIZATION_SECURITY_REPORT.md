# M7.3 会话授权与权限边界专项安全报告（G3）

> 日期：2026-12-15
> 结论：**SECURITY_VERIFIED（自动化与隔离 PostgreSQL 并发测试）**；未宣称真实钉钉端到端（G2 BLOCKED）。

## 1. 权限模型复核

保持 M7.2 既有模型，不合并权限：

- `collection_enabled`（采集）→ `upload_enabled`（上传）→ `ai_analysis_enabled`（AI 分析）必须逐层开启；权限链：`effective_collection = authorized & available & collection`，`effective_upload = effective_collection & upload`，`effective_ai = effective_upload & ai`。
- 后端为权威；Android 本地 Room 仅镜像，授权操作成功后更新，失败不改本地状态（UI 与授权 API 测试覆盖）。
- 非法组合（上传无采集、AI 无上传/采集）后端返回 400；关闭采集级联关闭上传/AI；暂停保留开关但有效权限全为 false；撤销清空开关并需重新授权。
- 非会话渠道（android_notification/android_share）不受会话授权层阻断（既有测试保持通过）。

## 2. 本阶段发现与修复

### 2.1 并发最终校验加固（本轮代码修复）

审查发现 M7.2 中 ingest 权限校验在写事务外执行，scheduler 权限校验与 AnalysisRun 创建、pipeline 持久化前最终校验未对授权行加锁，理论上存在“请求/调度检查通过后、写库前并发撤销/暂停”竞态窗口。

本轮最小修复（不改变 API 契约）：

1. `m7/authorization.py`：
   - 新增 `_lock_lookup` / `lock_upload_allowed` / `lock_ai_analysis_allowed`，使用 `SELECT ... FOR UPDATE` 锁定 `ConversationAuthorization` 行后计算有效权限。
   - `grant/pause/resume/revoke/update_permissions` 全部在 `transaction.atomic()` 内先 `SELECT ... FOR UPDATE` 锁定授权行，再更新状态/开关、写审计事件、取消活跃 AnalysisRun；`register_conversations` 同步已存在会话时也对授权行加锁。
   - `snapshot()` 审计快照补充 `effective_collection/effective_upload/effective_ai_analysis`，明确记录操作结果；仍不含聊天正文或凭据。
2. `services.ingest_item`：整个查重/编辑撤回更新/新建写入放入同一事务，事务开头持授权行锁执行上传权限校验；不通过直接 rejected，不写消息、不进入调度；重复上报同样受校验。
3. `m7/scheduler.py`：`schedule_for_message`、`schedule_analysis`、`schedule_run_for_context` 在创建 AnalysisRun 的事务内持授权行锁重新校验 AI 权限；撤销/暂停先提交时不会再创建新 run。
4. `m7/pipeline.py`：持久化事务内通过 `lock_ai_analysis_allowed` 持锁最终校验，撤销/暂停后丢弃模型结果并回滚，不写洞察/候选/证据/记忆、不标记消息已处理。

锁顺序：所有路径均先锁授权行，再操作消息/run/事件，未引入反向锁顺序；事务内仅本地数据库操作，不持锁等待外部 LLM 网络调用（LLM 调用前后分别校验）。

### 2.2 新增权限边界测试

后端 `tests/test_m7_2_authorization.py` 从 9 项扩展到 **23 项**：

- 权限组合矩阵（4 种合法组合端到端：生效标志、ingest 接受/拒绝、手动分析 202/403；4 种非法组合 400 且授权保持未授权）。
- 撤销取消所有活跃状态（pending/processing/retry_waiting）且后续 `schedule_for_message/schedule_analysis/schedule_run_for_context` 均不能新建 run；模型 0 调用。
- 暂停阻断手动触发，恢复后重新可用且保留原有权限配置。
- 行锁并发测试（`transaction=True` + 独立数据库连接线程）：
  - 上传进行中并发撤销：写事务等待授权行锁，撤销提交后重新校验拒绝，消息不落库。
  - 调度进行中并发撤销：调度事务等待授权行锁，撤销提交后不创建 AnalysisRun。
- 原有测试覆盖：新会话默认未授权、名称同步不改状态、授权/开关/暂停/恢复/撤销与非法组合、跨用户 404/空列表、未授权上传拒绝（含撤销后的重复上报）、仅上传不触发分析、撤销不删除消息、模型调用中撤销事务回滚、不可用/恢复、非会话渠道不受限、可观测性无正文、`migration_preflight` 只读。
- 审计事件字段断言加强：包含 `source_kind/conversation_id/action/actor/before/after/reason/created_at`；`before/after` 包含授权状态、三层开关及有效权限；无消息正文。

Android 新增 `DwsSyncRepositoryPermissionTest` **7 项**（Robolectric + Room 内存库 + Fake DwsGateway/Fake MessageApi，合成数据、无网络）：
1. 初始 sync 默认未授权；授权后 Room 镜像/有效权限更新正确。
2. 仅采集可本地保存消息但 Outbox 不入队；开启上传后回填本地消息到 Outbox 并上传。
3. 上传等待期间撤销上传权限：Outbox 置 `blocked`，`uploadPending` 0 次请求。
4. 网络失败等待 WorkManager 重试后撤销权限：重试路径发送前重检，阻断且无第二次 ingest 请求（覆盖 WorkManager 调用 `uploadPending()` 的重试入口）。
5. 后端返回 `CONVERSATION_UNAUTHORIZED`：该条目 `blocked`、联动刷新授权，后续重试不再发送。
6. 暂停/撤销阻断 `syncHistory`；恢复后可采集；撤销阻断上传且保留已采集本地消息（不删除）。
7. 进程重启模拟（同一 Room 库新建 Repository）：本地授权状态持久化；后端已撤销时启动同步刷新授权并阻断旧 Outbox，重启后 `uploadPending` 不发起越权上传。

Android 既有 `AuthorizationFormatTest`（权限矩阵/标签/DTO 契约）3 项与 Compose UI 测试（授权页按钮/开关/撤销确认/权限阻止计数等）21 项保持通过；测试总数 Android **46** 项。

## 3. 测试结果

| 测试 | 结果 |
| --- | --- |
| 后端全量 `pytest -q` | **243 passed**（含 23 项授权/安全专项测试；隔离 PostgreSQL） |
| Android `testDebugUnitTest` | **46 passed**（含 7 项 Repository 权限/重启测试、3 项格式/契约测试、21 项 Compose UI 测试） |
| 后端 `manage.py check` / `makemigrations --check` | 通过 / No changes detected |
| 跨用户隔离 | 授权详情/PATCH/grant/事件/可观测性按用户过滤，跨用户 404 或空统计 |

## 4. 安全审计清单

| 检查项 | 结果 |
| --- | --- |
| 服务端是否信任客户端授权状态 | 否。ingest/scheduler/pipeline 均重新查询/锁定后端授权行；Android 仅镜像与本地前置阻断 |
| 撤销后是否仍上传/调用 DeepSeek | 自动化测试覆盖上传前阻断、服务端拒绝、排队/处理中/重试等待 run 取消、模型返回后事务回滚；无越权 |
| 重试是否绕过权限 | Android `uploadPending` 每次执行前逐条重检；后端 ingest 每次请求重检（含 duplicate）；均通过测试 |
| App 重启是否恢复旧授权 | 授权字段持久化于 Room；启动同步后端权威状态；后端已撤销时旧 Outbox 被 block；服务端仍拒绝；测试通过 |
| 审计事件字段 | 会话 ID/来源/操作类型/actor/时间/前后快照（含状态、开关、有效权限、可用性、时间戳）/原因；无正文/密钥 |
| 日志/统计/Trace 敏感信息 | 可观测性不返回正文；后端日志仅 run id/attempt/code/status/token/耗时，错误截断；Android OkHttp 仅 debug 记录方法/URL/状态码（BASIC），release NONE；报告无真实聊天/密钥 |
| 凭据保护 | Android access/refresh token 使用 Android Keystore AES/GCM（TokenStore）；后端密钥仅环境变量（前端无 DeepSeek Key）；DWS 原生桥凭据位于 App 私有目录 `filesDir/dws`（未额外 Keystore 包裹，见残余风险） |
| 撤销 vs 删除生命周期 | 撤销/暂停只阻断采集/上传/分析，不删除本地或后端历史消息；删除为独立能力，未在授权撤销中隐式删除 |
| 并发 | 新增行锁与并发测试；模型网络调用不持锁 |
| 敏感输出 | 本报告、代码、测试无 Token/Cookie/密码/API Key；`.env` 未输出 |

## 5. 残余风险与未验证项

- 真实钉钉端到端撤销/暂停/重试路径未在真实数据上验证（G2 BLOCKED）；自动化已覆盖服务端与 Android 仓储路径。
- Android 自动化测试使用 Fake API + Robolectric/内存 Room，不是设备级 WorkManager 调度器集成测试；WorkManager 唯一入口 `DwsUploadWorker.doWork()` 仅调用 `dwsRepository.uploadPending()`，权限校验与重试检查由上述 Repository 测试覆盖。
- DWS 原生桥本地 keychain 位于 `filesDir/dws`，受应用沙箱/系统文件加密保护，但未使用 Keystore 额外包裹（P2 加固项，未破坏现有登录）。
- 未发现 P0/P1 级代码越权漏洞；本轮修复的并发锁窗口已由测试覆盖。
