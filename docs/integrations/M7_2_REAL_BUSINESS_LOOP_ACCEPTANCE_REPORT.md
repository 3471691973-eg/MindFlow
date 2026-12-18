# MindFlow M7.2 验收报告：真实业务闭环、会话级数据授权与自动化质量验收

> 日期：2026-12-15
> 范围：`backend/`、`android/`、`docs/`、`.claude/skills/`
> 最终结论：**CONDITIONAL PASS**
> 说明：核心代码、后端/Android 自动化测试、真实 DeepSeek 合成评估、隔离数据库迁移与回滚、OpenAPI 一致性全部通过；**真实钉钉消息端到端 AI 闭环、本轮真机重装验证与开发库迁移受外部条件限制标记 BLOCKED**（未擅自授权真实会话，未迁移开发库）。

---

## 1. 项目执行摘要

### 1.1 本次完成了什么

1. **G1 钉钉会话级授权系统**：新增 `ConversationAuthorization` / `ConversationAuthorizationEvent` 模型与迁移 `external_messages.0004`；会话使用稳定 `conversation_id`，支持 `unauthorized/authorized/paused/revoked` + 不可用 `unavailable`（由 `is_available` 计算），新会话默认未授权，授权/暂停/恢复/撤销与审计事件完整；不可用与恢复不丢失原授权状态。
2. **G2 三层独立权限控制**：采集/上传/AI 分析开关默认 false，链式一致性校验；服务端 ingest 强制上传权限、scheduler/pipeline 强制 AI 权限、撤销/暂停/关闭 AI 主动取消活跃 AnalysisRun 并在模型调用前/持久化前再次校验；Android Room 迁移 3→4 重置历史授权为未授权，Outbox 入队/执行/重试逐条检查并 `blocked`，服务端拒绝联动刷新；撤销不自动删除历史数据。
3. **G3 真实业务闭环**：完成授权链路下的完整代码路径与隔离环境测试；真实钉钉端到端因**没有用户明确指定并授权的测试会话**（禁止自动授权任何真实会话、禁止将真实聊天发送给 DeepSeek）标记 **BLOCKED**；真实 DeepSeek 使用隔离合成数据完成验证。
4. **G4 任务拆分/合并/去重与证据质量**：新增任务 Prompt `task_extraction/v3.md`（独立交付物才拆分、进度更新/补充转 update、同一交付补充合并不重复）；服务端强化任务关联（标题+描述相似度/bigram 覆盖）、pending 候选缺失字段合并、证据角色区分直接证据与上下文（`primary/supporting/context`）与上下文证据类型 `context`；真实 DeepSeek 23 场景评估全量通过（迭代修复 v2 的进度更新漏转 update）。
5. **G5 Android UI 自动化测试**：引入 Robolectric 4.18.1 + Compose UI Test 1.11.4（仅测试依赖），新增 21 项 Compose UI 自动化测试（DWS 授权页面状态/授权/暂停/恢复/撤销确认/不可用、工作台 loading/empty/error/retry/候选接受/忽略/编辑表单/证据/忙碌禁用、任务加载/空/错误/详情完成取消/新建表单、项目加载/错误重试/列表/动态证据/空）与 3 项授权格式/契约单测；总数 39 项 JVM 测试通过。
6. **G6 消息检索质量**：固定语料从 15 条扩展到 21 条、查询扩展到 11 个；新增停用词/最低阈值修正、上下文窗口+摘要检索查询、同义词组扩展、项目名称/关键词别名扩展、未完成任务上下文保留；同一语料 before/after 指标：Recall@3 0.8→1.0、Precision@3 0.5333→0.65、Recall@5 0.8→1.0、Precision@5 0.525→0.6333、无关命中 0、平均耗时 3.68ms→3.31ms；暂不建消息级向量索引（依据与触发条件见 §12）。
7. **G7 安全与隐私**：服务端不信任客户端授权状态；所有授权/分析/候选/项目 404 隔离；审计与指标不含正文；Prompt Injection 仍按不可信数据处理；Outbox 在真正发送请求前检查；模型调用中撤销丢弃结果；记录 DWS 本地 keychain 非 Keystore 包裹风险（未破坏现有登录）。
8. **G8 迁移/部署准备**：新增只读 `migration_preflight` 命令，读取开发库状态（8 项待迁移、无分叉、需备份）；隔离库验证 0004 前向/回滚/重迁；新增 4 核 4GB 部署资源评估与迁移操作文档；**未对开发库执行 migrate**。
9. **G9 可观测性**：新增 `GET /api/v1/messages/intelligence/observability`，按用户输出授权计数/有效权限、上下文待分析、AnalysisRun 状态与成功率/平均耗时/token、候选接受率、消息/同步状态计数（无正文）。
10. **G10/G11 回归与同步**：后端全量 229 项通过、Django check、迁移检查、OpenAPI snapshot（0 errors/9 warnings）通过；Android 39 项测试 + assembleDebug 通过；文档、Agent Memory 与项目技能同步更新。

### 1.2 当前系统是否可以实际使用

- 在隔离后端/隔离数据库下，后端授权 + 分析 + 任务闭环与 Android 授权/工作台/任务/项目页面（自动化 UI 测试）可运行。
- 真实钉钉端到端需用户指定测试会话并授权上传/AI 后验收；开发库迁移需授权；本轮设备重装被拒，未做 M7.2 真机复验。

### 1.3 状态标签汇总

| 标签 | 结果 | 证据 |
| --- | --- | --- |
| IMPLEMENTED | ✅ | 会话授权后端/Android/Outbox/分析门禁/UI/可观测/迁移预检/任务 v3/检索增强 |
| UNIT_TESTED | ✅ | 后端 229 项；Android 39 项（含 21 Compose UI） |
| INTEGRATION_TESTED | ✅（隔离 PG） | 授权→分析→候选→接受→任务、撤销阻断、模型调用中撤销等集成测试 |
| ANDROID_UI_TESTED | ✅ | `AndroidUiAutomationTest` 21 项 Robolectric Compose UI 测试 |
| MOCK_TESTED | ✅ | FakeLLMClient/合成状态 UI 测试全部通过 |
| REAL_DEEPSEEK_VERIFIED | ✅ | 隔离库合成 23 场景最终全量 23/23 成功，指标见 §8 |
| REAL_DINGTALK_VERIFIED | BLOCKED | 无用户选定并授权的测试会话；未自动授权、未发送真实聊天给 DeepSeek |
| REAL_E2E_VERIFIED | BLOCKED | 同上；完整真实钉钉→DeepSeek→Android→正式任务未执行 |
| REAL_DEVICE_TESTED | ⚠️ 部分/BLOCKED | M7.1 已有真机验证；本轮新 APK 安装被设备拒绝 `INSTALL_FAILED_ABORTED: User rejected permissions`，未干扰用户设备；M7.2 新授权 UI 仅自动化 UI 测试通过，真机复验 BLOCKED |
| DATABASE_MIGRATION_VERIFIED | ✅（隔离）/开发库未迁移 | 隔离库前向/回滚/重迁；开发库只读预检 8 项待迁移，未执行 migrate |
| OPENAPI_VERIFIED | ✅ | `openapi_snapshot --check` 通过，0 errors / 9 enum warnings |
| SECURITY_VERIFIED | ✅（自动化边界测试） | 未授权上传拒绝、撤销取消/阻断模型、跨用户 404、审计无正文、Prompt Injection 测试 |
| GRADLE_WRAPPER_VERIFIED | ✅（沿用 M7.1） | 官方 8.14.5 URL；本轮测试/构建经 Wrapper 成功 |

---

## 2. M7.2 架构变化

```text
DWS 会话列表 → Android Room 镜像 → POST conversation-authorizations/sync（新会话默认 unauthorized）
                                         │
用户授权/开关/暂停/恢复/撤销（Android → 后端 API 权威写入 + 审计事件）
                                         │
采集：syncHistory / 实时订阅 → 本地 canCollect（authorized+available+collection）
上传：Outbox 入队时 canUpload；执行/重试前逐条 canUpload → 后端 ingest 再校验
分析：scheduler is_ai_analysis_allowed → AnalysisRun → pipeline（加载上下文/调模型前/事务持久化前均校验）
撤销/暂停/关闭 AI → 取消活跃 AnalysisRun + Outbox blocked + 后续模型调用阻断（保留历史数据）
可观测：/messages/intelligence/observability 统计（无正文）
```

新增架构文档 [CONVERSATION_AUTHORIZATION.md](../architecture/CONVERSATION_AUTHORIZATION.md)。

---

## 3. 会话授权设计

- 粒度：`user + source + conversation_id` 唯一；会话名称仅展示，不用于权限判断；支持重复名称/改名。
- 状态：`unauthorized`（默认）、`authorized`、`paused`、`revoked`；不可用通过 `is_available=false` 对外表现为 `unavailable`，恢复后保留原授权状态。
- 开关：`collection_enabled`/`upload_enabled`/`ai_analysis_enabled` 默认 false；grant 默认仅开启采集，上传/AI 需显式开启。
- 一致性：上传需采集、AI 需采集+上传；关闭采集级联关闭上传/AI；非法组合 400；暂停保留开关但有效权限全 false；撤销清空开关需重新授权。
- 授权与同步状态独立：同步失败只更新同步状态（本地 `lastSyncStatus/lastSyncError` + 后端 `MessageSyncRecord`），不会自动撤销授权，也不会因同步失败阻止后续重试。
- 审计：`conversation_authorization_events` 记录 created/granted/updated/paused/resumed/revoked/unavailable/restored、actor、before/after、reason、时间，无消息正文。

---

## 4. 三层权限控制实现

| 层 | 服务端强制 | Android 强制 |
| --- | --- | --- |
| 采集 | 会话授权模型/API 维护；上下文另有 exclude 开关 | `syncHistory` 前检查 `canCollect`；每页前重查；实时订阅仅授权会话；`persistPage/persistMessage` 写前再次检查，撤销后停止 |
| 上传 | `ingest_item` 写库前 `is_upload_allowed`；不通过返回单条 `rejected/CONVERSATION_UNAUTHORIZED`（重复上报同样拒绝；通知/分享来源不受影响） | Outbox 入队仅在 `canUpload`；`uploadPending` 发送前逐条重查，未授权置 `blocked` 并显示计数；`CONVERSATION_UNAUTHORIZED` 响应置 blocked 并刷新授权镜像；授权恢复自动 unblock 并补传本地消息 |
| AI 分析 | `schedule_for_message`/`schedule_analysis`/`schedule_run_for_context` 过滤；手动触发返回 403；`run_analysis` 加载上下文后、LLM 调用前、事务持久化前校验；撤销/暂停/不可用/关闭 AI 主动把活跃 run 置 failed；调用中撤销丢弃已返回结果 | 无直接模型调用；仅通过后端授权会话触发分析；Android 不持有任何模型 Key |

竞态覆盖：入队后撤销、WorkManager/重试时撤销、重复上报撤销后拒绝、分析任务排队后暂停/撤销、模型返回过程中撤销、DWS 会话不可用/恢复、部分同步（`complete=false`）不误标缺失。

---

## 5. Android 页面修改

- **DWS 会话管理页**（`DwsSyncScreen.kt`）重构为会话授权与采集管理：
  - 展示会话名称/类型/稳定 ID、授权状态（未授权/已授权/已暂停/已撤销/会话不可用）、同步状态（尚未授权/已授权但未同步/正在同步/同步成功/不完整/失败/已暂停/已撤销）、最后同步时间与错误。
  - 授权、暂停、恢复、撤销（二次确认 + 可选原因）、采集/上传/AI 三层 Switch（按链式规则启用/禁用）、同步历史（仅有效采集可点）、Outbox 待上传/失败/**权限阻止**计数、授权成功/错误反馈。
  - 重构为 `DwsSyncContent` + `RevokeConversationForm` 便于自动化 UI 测试。
- **智能工作台/任务/项目**：拆出 `WorkbenchContent`/`TasksContent`/`ProjectsContent` 及 `EditCandidateForm`/`IgnoreForm`/`CreateTaskForm`，支持状态驱动 UI 自动化测试；行为保持既有后端数据源。
- **Room**：`MindFlowDatabase` version 3→4；`MIGRATION_3_4` 为会话增加 `authorizationId/authStatus/isAvailable/collectionEnabled/uploadEnabled/aiAnalysisEnabled/lastSyncStatus/lastSyncError`，Outbox 增加 `conversationId`，并将历史会话 `enabled=0`、授权重置未授权；`DwsSyncRepository` 初始化/刷新时调用后端 sync 并镜像状态；授权操作先调后端成功后本地更新。
- 演示数据隔离：继续保留 M7.1 的演示页标注；Welcom/Assistant 使用后端数据。

---

## 6. 后端 API 修改

新增（[API §19](../api/API_CONVENTIONS.md)）：
- `POST /messages/conversation-authorizations/sync`
- `GET /messages/conversation-authorizations`
- `GET/PATCH /messages/conversation-authorizations/{id}`
- `POST /messages/conversation-authorizations/{id}/grant|pause|resume|revoke`
- `GET /messages/conversation-authorization-events`
- `GET /messages/intelligence/observability`

行为变更：
- `POST /messages/ingest`：`dingtalk`/`feishu` 未获上传权限时单条 rejected `CONVERSATION_UNAUTHORIZED`（不落库、不排队分析）。
- `POST /messages/analysis-runs`：指定会话未获 AI 权限返回 `403 CONVERSATION_PERMISSION_DENIED`。
- 新错误码：`AUTHORIZATION_NOT_FOUND`、`CONVERSATION_UNAUTHORIZED`、`CONVERSATION_PERMISSION_DENIED`、`CONVERSATION_STATE_INVALID`。
- 管理命令：`migration_preflight`（只读预检）；`openapi_snapshot --check` 更新覆盖新 API。

---

## 7. Outbox 与 AnalysisRun 权限处理

- **Outbox（Android）**：
  - `persistPage`/`persistMessage` 先检查会话仍存在且 `canCollect`；仅 `canUpload` 时写入 Outbox（`conversationId` 冗余记录用于权限过滤）。
  - `uploadPending` 发送前逐条解析会话并检查 `canUpload`；不通过则 `outboxDao.block(reason)` + 消息 syncStatus=blocked，绝不进入 HTTP 请求；发送前最终列表仍只包含已校验条目。
  - 服务端返回 `CONVERSATION_UNAUTHORIZED` 时置 blocked 并调用 `syncConversationsToBackend()` 刷新镜像；其他错误仍走失败重试并下次重查。
  - 授权恢复上传时取消 `permission_*` blocked 并回填本地 `syncStatus=local` 消息（enqueue IGNORE 去重）。
- **AnalysisRun（后端）**：
  - `grant/pause/revoke/update_permissions` 在有效 AI 权限变为 false 时调用 `_cancel_active_runs`：pending/processing/retry_waiting → failed(`CONVERSATION_PERMISSION_DENIED`)，并清空上下文 pending 计数；不标记消息 failed（保留待授权后重排）。
  - `run_analysis`：开始校验 → LLM 前校验 → 事务内持久化前再次校验（不通过抛 `_AnalysisPermissionRevoked` 回滚；结果不落洞察/候选/证据/记忆，消息保持 pending）；权限错误不触发重试/不标记消息失败。

---

## 8. 真实 DeepSeek 验证结果

- 环境：已配置 DeepSeek（未输出密钥）；评估仅使用**合成消息** + 隔离数据库 `mindflow_m7_2_eval`（命令结束自动删除合成用户，随后数据库清理）。
- 最终全量（`task_extraction/v3`）实际指标（23 场景 / 23 次真实调用）：

| 指标 | 结果 |
| --- | --- |
| 调用次数 / 运行成功 | 23 / 23（100%） |
| JSON Schema 通过率 | 1.0 |
| 任务召回 / 误报 / 漏报 | 15/15；0；0 |
| 负责人 / 时间 / 证据 / 洞察类型 / 多负责人准确率 | 均 1.0（评估器判定） |
| 任务数量准确率 / 拆分准确率 / 合并准确率 | 1.0 / 1.0 / 1.0 |
| 重复任务率 | 0.0 |
| 平均延迟 | 1532.8 ms |
| 平均 Token / 总 Token | 3353.3 / 77,126 |
| Provider 错误 | 0 |

- 迭代对比：v2 首次全量（23 场景）Recall 0.8667、数量准确率 0.913/拆分 0.6667/合并 0.75（`task_progress_update` 未转 update；多消息说明文档场景未合并）；增加 v3 明确规则后重新全量评估达到上述 1.0。评估器为关键词/动作/证据启发式匹配，不代表全部真实私人聊天准确率；不做编造。
- 场景覆盖：普通聊天、明确/隐含任务、项目进展、截止、决策、风险、多消息上下文、任务更新/进度更新/完成/取消、闲聊、冲突、重复任务、负责人/时间不明确、多步骤单任务、两个独立任务、多负责人、讨论计划、闲聊动作词——均符合预期。

---

## 9. 真实钉钉验证结果

- **状态：BLOCKED**。本轮任务要求“只有用户明确选择并授权测试会话后才执行真实端到端；不要自动授权任何钉钉会话”。当前没有用户指定的测试会话与 AI 分析授权，因此：
  - 未自动授权任何真实 DWS 会话；
  - 未读取/上传/向 DeepSeek 发送真实聊天内容；
  - 未产生真实钉钉端到端验收结论。
- 既有 M7.1 已观察到真机 Native DWS 授权会话与 Outbox 真实消息自动上报隔离库；M7.2 代码已在默认未授权场景下阻断 Outbox（由后端/Android 自动化测试验证），但本轮未在真机复验（见 §13）。
- 复验步骤（需用户提供明确授权后）：选择 1 个测试会话 → Android 授权会话 → 开启上传/AI → 限定少量消息同步 → 隔离后端 → 真实 DeepSeek 分析 → 工作台查看证据/候选 → 接受 → 任务页确认。

---

## 10. 真实端到端流程结果

- **真实钉钉 → Android → 后端 → 真实 DeepSeek → Android → 正式任务：BLOCKED（见 §9）**。
- 隔离环境端到端（合成消息 + 真实 DeepSeek 评估 + 后端集成测试/Android UI 自动化）：
  - 后端测试 `test_observability_reports_permission_analysis_and_task_metrics` 覆盖授权→ingest→AnalysisRun→真实结构化输出（Fake）→候选→接受→任务→统计；
  - `test_m7_ai_eval_set.py` 18 场景覆盖完整 pipeline；
  - Android UI 自动化覆盖授权页面、工作台候选接受/忽略/编辑表单、证据、任务完成/取消、项目动态；
  - 未声称真实钉钉端到端通过。

---

## 11. 任务拆分、合并、去重评估

- v3 Prompt 规则 + 服务端逻辑 + 真实评估（见 §8）：
  - 多步骤单交付合并为 1 任务：通过；
  - 两个独立任务拆分为 2：通过；
  - 多负责人两个任务且负责人正确（张三/李四）：通过；
  - 同一任务后续补充合并/更新（含进度更新）为 update：通过；
  - 重复任务合并证据（1 个候选、2 条证据）：通过；
  - 讨论计划/闲聊动作词不建任务：通过；
  - 证据角色：后端新增测试验证主导证据为 `primary`、跨会话检索历史为 `context`/`context`；全部证据归属/存在性校验保留。
- 合成 `test_m7_ai_eval_set.py` 仍通过。

---

## 12. 消息检索评估

- 固定语料：21 条消息、11 个查询（含 1 个无关查询），评估脚本 `tests/test_m7_retrieval_quality.py` 输出 JSON；在同一语料上通过 `M7_RETRIEVAL_SYNONYMS_ENABLED` / `M7_RETRIEVAL_PROJECT_ALIAS_ENABLED` 开关对比基线/增强。

| 指标 | 基线（无同义词/项目别名） | 增强后 |
| --- | --- | --- |
| Recall@3 | 0.8 | **1.0** |
| Precision@3 | 0.5333 | **0.65** |
| Recall@5 | 0.8 | **1.0** |
| Precision@5 | 0.525 | **0.6333** |
| 证据覆盖率@3/@5 | 0.8 / 0.8 | **1.0 / 1.0** |
| 无关查询命中 | 0 | **0** |
| 平均检索耗时 | 3.68 ms | **3.31 ms** |

- 最差场景：`project_alias` / `abbreviation` Precision@3=0.3333（同一项目相关消息返回多条但仅一条被标为唯一相关）；无关查询“火星殖民计划”0 命中；耗时采样均在数毫秒级。
- 优化措施（按优先顺序）：关键词归一化/停用词/最低相关性阈值；同义词组查询扩展；项目名称/关键词别名（检索 query 附加项目相关 terms）；上下文窗口与摘要查询补全；未完成任务上下文保留；会话/时间/项目过滤与用户隔离保持不变。
- **未增加消息级向量索引**：增强后固定语料 Recall@3/5=1.0、无关命中 0；引入消息向量 outbox 会带来索引存储、编辑/撤回同步、恢复与部署复杂度（当前开发环境向量默认关闭）。触发条件：真实脱敏语料评估中出现同义词/改写漏召回导致重要任务漏检（建议阈值漏召回>20% 或人工抽检明显缺失）时，再复用现有 BGE Embedding + Qdrant 新增消息向量集合与 outbox（必须 user_id/conversation 权限过滤、编辑/撤回更新、幂等与故障恢复、与关键词 RRF 融合）。

---

## 13. Android 自动化测试结果

实际命令：

```text
cd android
JAVA_HOME="C:/Program Files/Microsoft/jdk-21.0.9.10-hotspot" ./gradlew testDebugUnitTest --offline
=> BUILD SUCCESSFUL
结果：6 个测试类共 39 tests，0 failures
  - AndroidUiAutomationTest: 21（Robolectric Compose UI：授权页/工作台/任务/项目/表单/证据/错误重试/空状态/忙碌禁用）
  - AuthorizationFormatTest: 3（权限矩阵/标签/契约序列化）
  - DtoSerializationTest: 5
  - WorkbenchDtoTest: 4
  - DwsMapperTest: 3
  - MockDwsGatewayTest: 3
JAVA_HOME=... ./gradlew assembleDebug --offline
=> BUILD SUCCESSFUL
```

- UI 自动化使用 Robolectric 4.18.1 + Compose UI Test 1.11.4（新增测试依赖；运行时 `Application` 使用普通 `Application` 隔离真实 `MindFlowApplication`/WorkManager/DB/网络；所有数据为合成状态，调用回调断言，不写后端/真实数据库）。
- 标签：**ANDROID_UI_TESTED**（JVM Robolectric）+ **MOCK_API_TESTED**；不是 **REAL_DEVICE_TESTED**（见下）。
- 本轮真机重装：执行 `adb install -r` 失败：`INSTALL_FAILED_ABORTED: User rejected permissions`（设备当时处于用户使用状态）；遵循不干扰用户设备/不卸载/不清数据原则未重试。M7.1 已有真机工作台/任务/项目验证记录；M7.2 新会话授权 UI 未真机手工复验，标记 **REAL_DEVICE_TESTED BLOCKED**。

---

## 14. 数据库迁移准备情况

- 只读预检：`manage.py migration_preflight` 输出（2026-12-15）：
  - 数据库 `mindflow@127.0.0.1:5432`，已应用 37，**待迁移 8**：`external_messages.0001/0002/0003/0004`、`projects.0001`、`tasks.0001/0002/0003`；无迁移分叉；需要备份。
  - **未对开发数据库执行 migrate**。
- 隔离库验证：
  - M7/M7.1 表前向/回滚/重迁（历史阶段已验证）；
  - 新增 `external_messages.0004`：隔离库迁移至 0003 后应用 0004 → 授权/事件表存在；回滚至 0003 → 两表移除；重新 0004 → 两表恢复；结果 `M7_2_MIGRATION_VERIFY_OK`。
- 部署准备：新增 [M7_2_DEPLOYMENT_AND_MIGRATION_PREP.md](../development/M7_2_DEPLOYMENT_AND_MIGRATION_PREP.md)，包含备份、执行顺序、迁移后验证、回滚限制/备份恢复、4 核 4GB 内存预算（Django/Gunicorn、PostgreSQL、Qdrant、BGE ONNX、worker）、日志备份与 Android HTTPS API 配置要求；未执行任何部署或生产配置修改。

---

## 15. 安全测试结果

- 授权与隔离：
  - 跨用户授权详情/PATCH/grant/事件列表 404/空；未授权会话 ingest 拒绝；未授权/未开 AI 触发分析 403；不可用会话阻止权限；非会话渠道（通知/分享）不受会话授权层阻断（测试通过）。
  - 权限组合矩阵测试：非法组合 400；关闭采集级联关闭上传/AI；暂停/撤销/不可用有效权限全部 false；授权状态与同步状态独立。
  - 撤销/暂停取消活跃 AnalysisRun（pending/processing/retry_waiting）；模型调用中撤销事务回滚，0 洞察/0 候选/0 证据，消息保持 pending；重复上报撤销后拒绝。
  - 撤销不删除原始消息；审计事件含 before/after/reason/actor 且不含消息正文；可观测性统计不含正文/密码。
- 隐私/凭据：
  - 后端日志仅记录 run id/attempt/code/status/token/耗时；错误消息截断；报告/文档无 API Key/Token/密码。
  - Android 登录 Token 使用 Android Keystore AES/GCM（既有 `TokenStore`）；DWS 原生桥凭据位于 App 私有目录 `filesDir/dws`（`config`/`keychain`），受应用沙箱与系统文件加密保护，但未额外使用 Keystore 包裹——已记录为 **P2 安全加固项**，未破坏现有 DWS 登录状态。
  - 未发现跨用户泄漏、未授权消息上传、撤销后继续模型调用、敏感凭据入库/入日志问题。

---

## 16. 性能与 Token 消耗

- 真实 DeepSeek 最终全量评估（23 场景）：平均响应延迟 **1532.8ms**，平均 Token **3353.3/场景**，总 Token **77,126**；Provider 错误 0。
- 历史/迭代评估累计 Token（开发验证消耗，实际账单以 DeepSeek 为准）：M7.1 约 135.8k + M7.2 v2 全量 73,857 + v3 全量 77,126 ≈ **286.8k tokens**（实际调用计量）。无无限重试。
- 上传/分析批量控制沿用：AnalysisRun 批量合并、上下文窗口/Token 预算、prefilter、重试次数上限与退避；授权撤销在模型调用前/持久化前中断，避免无效费用继续落库。
- 检索平均耗时约 3.31ms（测试语料规模）。生产 4C4GB 资源未实测（部署准备仅估算）。

---

## 17. 修改文件清单

### 新增文件

后端：
- `backend/apps/external_messages/m7/authorization.py`
- `backend/apps/external_messages/api/authorization_views.py`
- `backend/apps/external_messages/migrations/0004_conversationauthorization_and_more.py`
- `backend/apps/ai/prompts/analysis/task_extraction/v3.md`
- `backend/apps/common/management/commands/migration_preflight.py`（及 `apps/common/management/` 包）
- `backend/tests/test_m7_2_authorization.py`

Android：
- `android/app/src/main/java/com/mindflow/app/util/DwsAuthorizationFormat.kt`
- `android/app/src/test/java/com/mindflow/app/ui/AndroidUiAutomationTest.kt`
- `android/app/src/test/java/com/mindflow/app/data/remote/AuthorizationFormatTest.kt`

文档/技能：
- `docs/architecture/CONVERSATION_AUTHORIZATION.md`
- `docs/modules/conversation-authorization.md`
- `docs/development/M7_2_DEPLOYMENT_AND_MIGRATION_PREP.md`
- `docs/integrations/M7_2_REAL_BUSINESS_LOOP_ACCEPTANCE_REPORT.md`
- `.claude/skills/mindflow-device-verification/SKILL.md`（M7.2 更新）
- `.claude/skills/mindflow-regression-check/SKILL.md`（M7.2 工具命令）

### 修改文件

后端：
- `apps/external_messages/models.py`、`services.py`（ingest 上传校验）
- `apps/external_messages/m7/scheduler.py`（AI 授权过滤）、`pipeline.py`（权限前后校验、上下文证据角色、候选合并、任务关联、近重复洞察合并前移、关闭查询上下文保留）、`linking.py`（任务相似度/候选去重）、`retrieval.py`（同义词/项目别名/基线阈值/未完成任务上下文）
- `apps/external_messages/api/intelligence_views.py`（手动触发 403、可观测性）、`api/urls.py`、`api/views.py`、`serializers.py`
- `apps/external_messages/management/commands/evaluate_m7_analysis.py`（23 场景与拆分/合并/多负责人指标、合成会话授权）
- `apps/ai/prompts.py`（task v3/version）、`config/settings/base.py`（JSON mode、检索开关）、`apps/common/error_codes.py`
- `apps/projects/api/views.py`（M7.1/2 OpenAPI 注解等既有改动）
- `tests/auth_helpers.py`、`tests/test_messages.py`、`tests/test_m7_intelligence.py`、`tests/test_m7_ai_eval_set.py`、`tests/test_m7_retrieval_quality.py`、`tests/test_m7_deepseek_provider.py`（权限测试适配/新增）
- `docs/api/API_CONVENTIONS.md`、`docs/api/openapi.yaml`、`docs/database/DATABASE.md`、`docs/ai/AI_GUIDELINES.md`、`docs/README.md`、`docs/MVP_ROADMAP.md`、`docs/modules/INDEX.md`、`docs/modules/external-messages.md`、`docs/modules/ai-intelligence.md`、`docs/modules/tasks.md`、`docs/modules/projects.md`

Android：
- `data/local/DwsEntities.kt`、`data/local/DwsDao.kt`、`data/local/MindFlowDatabase.kt`（version 4 + MIGRATION_3_4）、`MindFlowApplication.kt`（注册迁移）
- `data/dws/DwsModels.kt`、`data/dws/DwsMapper.kt`、`data/remote/dto/ApiDtos.kt`、`data/remote/MindFlowApi.kt`
- `data/repository/DwsSyncRepository.kt`（授权同步/门禁/Outbox blocked/恢复回填）
- `ui/MindFlowViewModel.kt`、`ui/screens/DwsSyncScreen.kt`（会话授权管理 UI）
- `ui/screens/WorkbenchScreen.kt`、`ui/screens/TasksScreen.kt`、`ui/screens/ProjectsScreen.kt`（纯内容/表单拆分以支持 UI 测试，行为一致）
- `app/build.gradle.kts`、`gradle/libs.versions.toml`（测试依赖 Robolectric/Compose UI Test；既有官方 Wrapper 保留）
- 测试：`data/dws/MockDwsGatewayTest.kt` 更新为默认未授权断言

文档/规则/记忆：
- `README.md`、`AGENTS.md`、`CLAUDE.md`、`.cursor/rules/mindflow.mdc`、Agent Memory `project-m7-ai-context.md` / `MEMORY.md`

### 删除

无业务文件删除；未删除用户数据；仅删除本轮创建的隔离测试数据库（开发库未动）。

---

## 18. 已知问题

- P0：无已知 P0。
- P1：
  1. 真实钉钉端到端 AI 闭环 BLOCKED（无用户选定并授权的测试会话；禁止自动授权）。
  2. 本轮真机重装被用户设备拒绝，M7.2 新授权 UI 未做真机手工复验（UI 自动化测试通过）。
  3. 开发数据库仍有 8 项迁移待应用（需授权；本轮只读预检，未执行）。
- P2：
  1. DWS 原生桥本地 keychain 位于 App 私有目录而非 Keystore 额外包裹；需与上游 keychain 格式协同加固。
  2. Android 自动化 UI 测试中文本输入对话框采用提取表单组件测试（Robolectric 下 Dialog+输入框存在空闲等待问题），未覆盖真实 Dialog 窗口像素级渲染；真机/后续 instrumented 测试可补足。
  3. 真实 DeepSeek 评估为固定 23 条合成场景 + 启发式评估器，不代表私人聊天全量准确率；需持续扩展脱敏测试集。
  4. 未建立消息级语义向量索引；当前同义词/项目别名/上下文增强在固定语料 Recall@3/5=1.0，真实语料需持续监测。
- P3：
  1. Android 未增加 Repository+MockWebServer 的 JVM 集成测试（授权/Outbox 仓储逻辑通过后端集成测试、UI 测试与代码审查覆盖；真机运行未完成）。
  2. APK 覆盖更新在 vivo 上会导致加密会话 token 失效需重新登录（M7.1 观察，未定位/修复）。
  3. API 文档 OpenAPI 仍存在 9 个 enum 命名 warning（不影响 0 errors/契约字段）。

---

## 19. 阻塞事项

| 阻塞 | 原因 | 所需条件/后续步骤 |
| --- | --- | --- |
| REAL_DINGTALK_VERIFIED / REAL_E2E_VERIFIED | 未获得用户对具体钉钉测试会话的采集/上传/AI 授权；禁止自动授权/禁止发送真实聊天给模型 | 用户指定测试会话/测试账号并明确授权；按 §9 步骤在隔离后端最小化执行 |
| 本轮真机 M7.2 复验 | `adb install -r` 返回 `INSTALL_FAILED_ABORTED: User rejected permissions`（设备处于使用中，未重试/未卸载/未清数据） | 设备空闲并允许安装更新 APK 后，按 Skill 验证会话授权/撤销/Outbox blocked/工作台/任务/项目 |
| 开发库迁移 | 未获用户明确批准；禁止擅自迁移现有开发数据库 | 批准后执行备份 + `migration_preflight` + `migrate`（建议先在克隆隔离库演练） |

---

## 20. 下一阶段建议

1. 先关闭 M7.2 阻塞：用户指定测试钉钉会话并授权最小化验证真实闭环；在设备空闲时重装 APK 完成真机授权/撤销/Outbox 验证；授权后按迁移文档执行开发库迁移。
2. M8 建议（前置条件：M7.2 真实闭环与迁移验收完成）：
   - 任务提醒/截止预警（时区、免打扰、通知权限）；
   - 飞书适配器接入（复用现有会话授权/上传/AI 三层与适配器边界）；
   - 独立“删除会话历史数据”能力与原始消息/证据/洞察/任务的级联策略审计；
   - DWS 凭据 Keystore 包裹与上游 keychain 兼容评估；
   - 消息级语义检索（按 §12 触发条件评估实施）；
   - Android instrumented/真机 CI 与 Repository MockWebServer 测试补全。

---

## 最终结论

**CONDITIONAL PASS**：会话授权设计/三层权限/服务端与 Android 强制/Outbox 与 AnalysisRun 阻断/任务与检索优化/Android Compose UI 自动化/真实 DeepSeek 合成评估/隔离迁移与回滚/可观测性与部署准备均完成并有实际测试证据；真实钉钉端到端、本轮真机重装与开发库迁移受外部授权/设备条件限制保持 BLOCKED，未伪造成功。
