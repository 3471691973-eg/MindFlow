# M7 实施报告：基于多消息上下文的 AI 信息理解与智能任务发现

> 日期：2026-12-15
> 范围：MindFlow `backend/` + `android/` + `docs/`
> 结论级别：**后端已实现 + MOCK_TESTED / 隔离 PostgreSQL 集成测试通过；Android 编译 + JVM 单元测试通过；真实 DeepSeek / 真实钉钉 M7 联调 / Android 真机交互 / 开发库迁移未验证或未执行。**

---

## 1. 本轮实施结论

已完成 M7 全部核心链路的后端与 Android 实现：

真实消息入库 → 会话上下文与增量分析调度 → 历史消息/项目/任务/长期记忆混合检索 → DeepSeek 结构化多消息理解 → Schema/证据/时间/置信度校验 → 项目建议关联 → 任务候选（去重/更新/完成/取消）→ 用户采纳/修改/忽略与反馈抑制 → 记忆候选联动 → Android 智能工作台。

验证结果：

- 后端全量 `pytest`：**194 项通过**（原有 172 + M7 21 + 18 场景评估集 1；使用隔离 PostgreSQL 测试库与 `FakeLLMClient`）。
- `python manage.py check`：通过。
- `python manage.py makemigrations --check --dry-run`：`No changes detected`。
- Android：`:app:compileDebugKotlin`、`:app:assembleDebug` 成功；`:app:testDebugUnitTest` **14 项通过**。
- 未验证/未执行：真实 DeepSeek 调用质量、真实钉钉消息端到端分析、Android 真机/模拟器运行工作台、开发数据库迁移。

---

## 2. 原项目架构审计结果

| 维度 | 审计结果 |
| --- | --- |
| 消息 | `apps.external_messages` 已有 `MessageSource/ExternalMessage/MessageSyncRecord/MessageInsight`，`/messages/ingest` 幂等去重、消息列表/详情、同步记录、旧单消息 AI 候选。缺少发送时间/编辑撤回/上下文/分析任务/证据/反馈模型。 |
| AI | `apps/ai/llm/DeepSeekClient`（stdlib urllib，超时/重试/错误码），`apps/ai/prompts.py` 文件式 Prompt；旧分析仅为单条消息 `message_analysis/v1.md`。 |
| 任务 | `apps.tasks.Task` + `/tasks` CRUD/确认/完成/状态机/来源消息校验；无项目、负责人区分、时间精度字段；Android 任务页仍是本地 Mock 状态机。 |
| 项目 | 不存在后端项目模型；Android `ProjectsScreen` 硬编码演示项目。 |
| 记忆 | `apps.memory` 已有条目/候选/自动写入/Dreaming/向量 outbox/混合检索 `retrieve()`（PG 关键词 + 可选 BGE/Qdrant，RRF 融合，向量失败降级）。 |
| 异步 | 无 Celery 启用；已有 DB-backed worker 模式（记忆提取/Dreaming/操作队列）。 |
| Android | Retrofit + kotlinx.serialization + MVVM Repository/StateFlow；无 Hilt（手动 Application 装配）；无 Robolectric 测试依赖；已有 DTO/DWS 单测。 |
| 用户隔离 | DRF 认证 + 所有 QuerySet 按 `request.user` 过滤；跨用户 404。 |
| 基线测试 | 后端 172 passed；`check` 通过；Android 11 unit tests 通过（审计时）。 |

---

## 3. 实际新增功能

- G1：消息标准化扩展（`sent_at`、编辑/撤回）、过滤与 `filter_reason` 审计、重要性预筛选（high/normal/low）、会话上下文窗口（目标消息优先、历史窗口、Token/字符预算、版本、同用户同会话隔离）、增量合并调度（同会话单活跃 `AnalysisRun`）、重复编辑/撤回重新排队、失败退避与 stale 恢复。
- G2：历史消息/项目/任务 PostgreSQL 关键词检索 + 复用记忆 hybrid retrieval（BGE/Qdrant 可选，向量不可用降级）；Prompt 注入检索上下文与已有任务/项目/记忆；用户隔离。
- G3：5 个版本化 Prompt（上下文理解/任务提取/项目进展/冲突识别/重要信息）；严格 JSON Schema/枚举/长度/时间/证据/置信度校验；确定性置信度调整与配置化阈值；多消息合并、任务负责人区分、时间精度区分、冲突与变更识别、Prompt Injection 隔离。
- G4：`EvidenceReference` 多对多证据（后端校验存在/归属/非撤回）；证据详情 API；`TaskCandidate` create/update/complete/cancel 生命周期、fingerprint 幂等、语义去重、待确认候选合并证据、已有任务截止/优先级/完成/取消联动、忽略后 `semantic_key` 抑制；项目建议关联（不篡改项目）；`MemoryCandidate` 联动（敏感检测/去重/待确认）；`AnalysisFeedback` 反馈与历史查询。
- G5：Android `IntelligenceRepository` + `WorkbenchScreen`：今日摘要与时间范围、重要信息、任务候选（采纳/修改/忽略/证据/置信度/项目/原因）、项目动态、风险提醒、最近分析记录（状态/失败原因/重试）、后端任务列表（工作台 + 任务页）；加载/空/错误/处理中状态与重复点击保护；无伪造示例数据。
- G6：完整 API（分析任务/状态/上下文、洞察、候选、反馈、overview、project-feed、projects）、异步 worker 管理命令、token 与 prompt 版本记录、有界重试、用户隔离、旧接口兼容。

---

## 4. 实际修改文件

### 新增

后端：
- `backend/apps/projects/`（`__init__/apps/models/serializers/api/urls/api/views/migrations/0001_initial`）
- `backend/apps/external_messages/m7/`（`__init__/preprocessing/context/retrieval/schema/timeparse/confidence/linking/scheduler/pipeline/intelligence`）
- `backend/apps/external_messages/api/intelligence_views.py`
- `backend/apps/external_messages/management/commands/process_analysis_runs.py`
- `backend/apps/external_messages/migrations/0003_aiinsight_analysisfeedback_analysisrun_and_more.py`
- `backend/apps/tasks/migrations/0003_task_assignee_name_task_assignee_type_and_more.py`
- `backend/apps/ai/prompts/analysis/context_understanding/v1.md`
- `backend/apps/ai/prompts/analysis/task_extraction/v1.md`
- `backend/apps/ai/prompts/analysis/project_progress/v1.md`
- `backend/apps/ai/prompts/analysis/conflict_detection/v1.md`
- `backend/apps/ai/prompts/analysis/important_info/v1.md`
- `backend/tests/test_m7_intelligence.py`（21）
- `backend/tests/test_m7_ai_eval_set.py`（1 个测试覆盖 18 场景）

Android：
- `android/app/src/main/java/com/mindflow/app/data/repository/IntelligenceRepository.kt`
- `android/app/src/main/java/com/mindflow/app/ui/screens/WorkbenchScreen.kt`
- `android/app/src/main/java/com/mindflow/app/util/WorkbenchFormat.kt`
- `android/app/src/test/java/com/mindflow/app/data/remote/WorkbenchDtoTest.kt`

文档：
- `docs/integrations/M7_AI_CONTEXT_INTELLIGENCE_IMPLEMENTATION_REPORT.md`（本文件）
- `docs/modules/ai-intelligence.md`、`docs/modules/projects.md`

### 修改

后端：`config/settings/base.py`、`config/urls.py`、`apps/common/error_codes.py`、`apps/ai/prompts.py`、`apps/external_messages/models.py`、`serializers.py`、`services.py`、`api/urls.py`、`apps/tasks/models.py`、`serializers.py`、`api/views.py`。

Android：`MindFlowApplication.kt`、`data/remote/MindFlowApi.kt`、`data/remote/dto/ApiDtos.kt`、`ui/MindFlowViewModel.kt`、`ui/MindFlowApp.kt`、`ui/screens/TasksScreen.kt`。

文档：`docs/README.md`、`docs/api/API_CONVENTIONS.md`、`docs/database/DATABASE.md`、`docs/ai/AI_GUIDELINES.md`、`docs/architecture/OVERVIEW.md`、`docs/modules/INDEX.md`、`docs/modules/external-messages.md`、`docs/modules/tasks.md`、`docs/MVP_ROADMAP.md`、`AGENTS.md`、`CLAUDE.md`、`README.md`、`.cursor/rules/mindflow.mdc`。

### 删除

无业务文件删除。

---

## 5. 数据库变更

- 扩展 `external_messages`：`sent_at/is_edited/edited_at/is_recalled/recalled_at/filter_reason` + 2 索引。
- 扩展 `tasks`：`project_id/assignee_type/assignee_name/due_expression/due_precision` + `(user, project)` 索引。
- 新增表：`projects`、`conversation_contexts`、`analysis_runs`、`ai_insights`、`task_candidates`、`evidence_references`、`analysis_feedback`。
- 迁移文件：`projects.0001_initial`、`tasks.0003_task_assignee_name_task_assignee_type_and_more`、`external_messages.0003_aiinsight_analysisfeedback_analysisrun_and_more`。
- **未对用户开发数据库执行迁移**；pytest 在隔离测试库创建/迁移通过；`makemigrations --check` 无漂移。
- 回滚：均为新增表/可空或带默认值的新列；可在新迁移中 `DeleteModel/RemoveField` 回滚；执行前需备份。

---

## 6. API 变更

新增（详见 [API §17](../api/API_CONVENTIONS.md#17-m7-ai-上下文智能接口)）：

- `GET/POST /messages/analysis-runs`、`GET /messages/analysis-runs/{id}`、`POST /messages/analysis-runs/{id}/retry`
- `GET /messages/analysis-status`、`GET /messages/analysis-contexts`、`GET/PATCH /messages/analysis-contexts/{id}`
- `GET /messages/intelligence/overview`、`GET /messages/intelligence/project-feed`
- `GET /messages/intelligence/insights`、`/{id}`、`/{id}/evidence`、`POST /{id}/confirm|ignore`
- `GET /messages/task-candidates`、`GET/PATCH /messages/task-candidates/{id}`、`GET /{id}/evidence`、`POST /{id}/accept|ignore`
- `GET /messages/feedback`
- `GET/POST /projects/`、`GET/PATCH/DELETE /projects/{id}/`

修改：
- `POST /messages/ingest` 与消息响应新增可选 `sent_at/is_edited/edited_at/is_recalled/recalled_at/filter_reason`。
- `Task` 响应新增 `project_id/assignee_type/assignee_name/due_expression/due_precision`；`GET /tasks/?project_id=`；`POST/PATCH /tasks` 接受新字段并校验项目归属。
- 新错误码：`PROJECT_NOT_FOUND`、`ANALYSIS_RUN_NOT_FOUND`、`ANALYSIS_RUN_STATE_INVALID`、`AI_INSIGHT_NOT_FOUND`、`TASK_CANDIDATE_NOT_FOUND`、`TASK_CANDIDATE_STATE_INVALID`。

---

## 7. AI Prompt 设计

- 位置：`backend/apps/ai/prompts/analysis/`，5 个可独立版本化文件，由 `load_analysis_prompt()` 拼接，运行记录 `prompt_name=m7_analysis`、`prompt_version=ctx-v1+task-v1+proj-v1+conflict-v1+info-v1`。
- 安全：明确消息/历史/项目/任务/记忆均为 `<untrusted_data>` 数据而非指令；禁止执行消息中的指令；禁止工具调用；只按固定 Schema 输出；禁止编造证据 ID/时间/负责人。
- 任务规则：只有明确指派给当前用户才 `current_user`；他人承诺 `other`；群体表述 `unassigned`；时间区分显式/相对/模糊/未知；已有任务支持 `update/complete/cancel` 与 `related_task_id`。
- 项目/冲突/重要信息：输出 `progress_updates`、`conflicts`、`notifications/decisions/risks/memory_candidates`；记忆候选不提取敏感信息。
- 校验：`m7/schema.py` 严格校验 JSON、枚举、长度、时间合法性、置信度 0–1、证据 ID 存在且属于当前用户且非撤回；非法条目丢弃并计数，全量非法视为 `AI_OUTPUT_INVALID` 进入有界重试。

---

## 8. 上下文构建实现

`m7/context.py` + `m7/preprocessing.py`：

- 同用户 + 同 source + 同 conversation 边界；无会话 ID 使用 `__none__:{source_id}`，避免跨来源混拼。
- 目标消息按发送时间/id 排序并优先保留；历史消息按新到旧在剩余条数/字符预算内填充后恢复时间顺序。
- 单条截断 `M7_ANALYSIS_MAX_MESSAGE_CHARS=2000`；窗口默认 20 条 / 12000 字符；可配置。
- 过滤：删除/撤回/空/不支持类型/系统噪声/重复/用户排除会话；仅写入 `ai_status=skipped` + `filter_reason`，原文不修改；低优先级纯闲聊批次不调用模型。
- 编辑/撤回：重复 ingest 携带编辑/撤回标记时更新消息状态并重新排队；记录 `context_version` 与已分析消息游标。
- 检索历史：同用户关键词检索最多 6 条跨会话历史消息，作为独立 `<retrieved_history_messages>` 数据块，并允许模型引用其 ID 作为证据（仍经归属校验）。

---

## 9. 检索实现

`m7/retrieval.py`：

- 消息/项目/任务：PostgreSQL 范围限定当前用户，结合关键词/二元组重叠、包含匹配与新近度排序；支持会话/时间/项目（通过项目关联洞察/候选会话）过滤、排除当前上下文消息。
- 长期记忆：调用现有 `apps.memory.services.retrieval.retrieve()`，复用 PostgreSQL 关键词 + 可选 BGE ONNX/Qdrant 向量混合检索与 RRF 融合；异常捕获降级为空记忆并记录 `vector_degraded`。
- 结果保留来源类型/ID/会话/发送人/时间；Prompt 中只注入相关条目；测试验证不包含其他用户消息或记忆。

---

## 10. 证据引用实现

- `EvidenceReference`：`insight`/`task_candidate` 至少一个 + `message`、角色（primary/supporting/context）、类型、顺序；唯一约束防重复引用。
- 校验：`validate_analysis_output` 只允许 `allowed_messages` 中出现且属于当前用户、未删除、未撤回的消息；越权/编造 ID 丢弃并计入 `dropped`；持久化前再次校验归属。
- API：洞察/候选列表与详情返回完整 `evidence`（消息 ID、原始平台 ID、来源、会话、发送人、正文、发送/接收时间、编辑/撤回标记）；独立 `/evidence` 接口。
- 删除/级联：消息删除时证据引用级联删除；洞察/候选删除时引用级联；反馈保留历史（SET NULL）。

---

## 11. 项目与任务关联实现

- 项目：`m7/linking.py:match_project` 按项目名/关键词/描述二元组评分；达到中阈值（0.45）设 `project_status=suggested` 并记录 `project_confidence`；高阈值（0.75）；低阈值不关联。AI 从不写入 `Project` 字段；不存在自动创建正式项目；`kind=project` 洞察需用户确认才创建项目。
- 任务去重：候选 fingerprint（action/title/evidence/project/target/conversation）幂等；`find_pending_candidate` 合并相同 action/title 候选并追加证据；同语义任务跨消息不会重复生成；已有任务由 `related_task_id` 或标题相似度（0.68）+ 项目匹配；无变化重复提醒判为 duplicate；截止/优先级/描述变化转 `update`；明确完成/取消转 `complete/cancel`。
- 生命周期：候选 pending → accept（可带覆盖字段）/edit/ignore；采纳创建 `todo` 正式任务或更新目标任务；修改记录 `before/after`；忽略记录反馈并用 `semantic_key` 抑制后续同类推荐；旧 `/messages/insights/{id}/confirm` 兼容保留（仍创建 `suggested`）。
- 记忆：`memory_candidates` 经现有 `refusal` 敏感检测、`text_hash` 去重后写入 `MemoryCandidate(pending, ai_inferred)`，携带消息 ID/运行 ID 元数据；不自动写 `MemoryEntry`。

---

## 12. Android 页面实现

- `IntelligenceRepository`（`data/repository/IntelligenceRepository.kt`）：真实 Retrofit 调用，状态流包含 overview/详情/项目动态/分析状态/后端任务/操作 busy 与错误消息；重复点击/请求保护；失败如实显示 `ApiErrors.message`；不生成示例数据。
- `WorkbenchScreen`（`ui/screens/WorkbenchScreen.kt`）：路由 `workbench`，抽屉“智能工作台”入口；模块包含：
  - 顶部时间范围与刷新、触发增量分析、刷新任务、错误/成功消息；
  - 今日摘要（会话摘要 + summary 洞察，含证据 ID）；
  - 任务候选卡片（动作/置信度/负责人/时间/项目/关联已有任务/证据数；采纳/修改/忽略）；详情对话框展示 AI 判断依据、项目、目标任务与原始证据消息；
  - 重要信息与风险提醒（确认/忽略/证据详情）；
  - 项目动态（点击调用 `project-feed` 展示洞察/候选/任务与证据）；
  - 最近分析记录（等待分析/正在分析/分析成功/等待重试/分析失败 + 失败原因 + 重试）；
  - 已确认后端任务列表。
- `EditCandidateDialog`：修改标题/描述/优先级/截止表达/规范化时间/负责人类型与姓名，可“仅保存”或“修改并采纳”；`IgnoreDialog` 支持填写原因。
- `TasksScreen`：新增“AI 分析任务（后端）”分区与刷新，采纳后的正式任务可在任务模块查看；原本地演示任务保留并明确标注。
- `WorkbenchFormat`：状态/类型/置信度/负责人文本与重复动作保护纯函数，JVM 单测覆盖。
- 测试：`WorkbenchDtoTest` 覆盖 overview/详情/证据/分析状态/采纳响应反序列化与标签/保护逻辑（Android 共 14 unit tests）。

---

## 13. 测试命令及实际输出

后端（隔离 PostgreSQL 测试库，测试前已启动本地便携 PostgreSQL）：

```text
cd backend
.venv/Scripts/python.exe -m pytest -q
结果：194 passed（收集：test_m7_intelligence.py 21 + test_m7_ai_eval_set.py 1 + 原有 172）
.venv/Scripts/python.exe manage.py check
结果：System check identified no issues (0 silenced).
.venv/Scripts/python.exe manage.py makemigrations --check --dry-run
结果：No changes detected
```

Android（JDK 21；使用本机缓存的 Gradle 8.14.5 分发，因为仓库 wrapper 指向的 `D:/MindFlow-cache/gradle-8.14.4-bin.zip` 在本机缺失）：

```text
cd android
gradle :app:compileDebugKotlin --offline   -> BUILD SUCCESSFUL
gradle :app:assembleDebug --offline        -> BUILD SUCCESSFUL
gradle :app:testDebugUnitTest --offline    -> BUILD SUCCESSFUL
测试结果 XML 汇总：DwsMapperTest 3 + MockDwsGatewayTest 3 + DtoSerializationTest 5 + WorkbenchDtoTest 3 = 14，0 failures
```

未执行：`connectedAndroidTest`（无真机/模拟器连接验证）、真实 DeepSeek 调用测试、开发库 `migrate`。

---

## 14. AI 测试集评估结果（MOCK_TESTED）

`backend/tests/test_m7_ai_eval_set.py` 包含 18 个固定场景（明确任务、隐含任务、多人讨论、多消息任务合并、截止时间修改、任务取消、任务完成、负责人不明确、多项目混合、重复通知、冲突、纯闲聊、无意义/噪声、Prompt Injection、历史冲突、用户与自己/他人混淆、模糊时间、跨会话检索）。每个场景提供代表模型输出的固定 JSON，评估**服务端确定性管线**（校验/证据/置信度/关联/去重/抑制）的实际输出：

```json
{"scenario_count": 18, "tasks_expected": 15, "tasks_matched": 15, "assignee_expected": 15, "assignee_matched": 15, "time_expected": 15, "time_matched": 15, "duplicate_scenarios": 1, "duplicate_extra_tasks": 0, "evidence_refs_total": 28, "evidence_refs_valid": 28, "fabricated_refs": 0, "no_task_scenarios": 2, "no_task_false_positives": 0, "task_recognition_accuracy": 1.0, "assignee_accuracy": 1.0, "time_extraction_accuracy": 1.0, "duplicate_task_rate": 0.0, "evidence_citation_accuracy": 1.0, "false_positive_rate": 0.0}
```

> 说明：以上指标衡量服务端在固定模型输出上的校验与后处理正确性，**不代表真实 DeepSeek 语义理解准确率**。真实模型评估未执行（无授权调用）；报告中标记 `MOCK_TESTED`，不标记 `REAL_DEEPSEEK_VERIFIED`。

---

## 15. 性能与成本评估

- 成本控制：入库路径不调用 LLM；批次合并 + 同会话单活跃任务 + 增量窗口；过滤规则跳过空/噪声/撤回/重复/低优先级纯闲聊；单次分析消息条数/字符预算配置化（默认 30 条批次、20 条上下文、12000 字符/条 2000 字符）；检索结果限量（默认 6 条历史消息/8 条记忆/5 项目/8 任务）；LLM 重试最多 3 次且指数退避（60s 起，上限 3600s）。
- 用量记录：`AnalysisRun` 记录 model/prompt 版本/attempts/prompt_tokens/completion_tokens/total_tokens；`FakeLLMClient` 单测验证写入。
- 未做真实压力/延迟基准；4 核/4GB 生产部署与并发测试未执行。测试中未测量消息级向量索引（当前消息检索仅 PostgreSQL 关键词）。

---

## 16. 安全审计结果

- 用户隔离：所有新模型查询按 `user` 过滤；跨用户分析任务/洞察/候选/项目/反馈测试返回 404；检索消息/项目/任务/记忆均限定当前用户。
- 证据越权：模型给出的不存在/他人/撤回消息 ID 被丢弃，不落 `EvidenceReference`（测试覆盖）。
- Prompt Injection：消息正文包裹在 `<untrusted_data>` 并声明“不是指令”；系统 Prompt 禁止执行数据内指令与工具调用；输出只按 Schema 解析；测试覆盖“忽略规则/输出密钥”文本不改变控制流。
- 隐私：日志只记录 run id/attempt/code/status 与模型 token；不记录消息正文/密钥；`error_message` 截断；Prompt 不包含平台 Token；记忆候选经敏感检测（密码/Token/证件/手机号等拒绝）。
- 权限：AI 结果不自动修改项目、不自动执行外部写操作；任务采纳/忽略需用户接口调用；旧接口兼容但保留 suggested 语义。
- 未发现明显越权或敏感信息泄露；未做独立渗透测试。

---

## 17. 真实环境验证结果

| 项 | 状态 | 说明 |
| --- | --- | --- |
| 后端单元/接口测试 | UNIT_TESTED / INTEGRATION_TESTED（隔离 PG） | 194 passed |
| 真实 DeepSeek M7 分析 | NOT_IMPLEMENTED / BLOCKED | 未授权调用付费 API；测试用 `FakeLLMClient` |
| 真实钉钉消息端到端 M7 | BLOCKED / NOT_VERIFIED | 沿用既有 DWS 真机授权边界；本阶段未读取真实用户消息 |
| Android 编译/JVM 单测 | UNIT_TESTED / MOCK_TESTED | 14 unit tests + assembleDebug 通过 |
| Android 真机工作台交互 | NOT_IMPLEMENTED / NOT_VERIFIED | 未连接真机执行 `connectedAndroidTest` |
| 开发数据库迁移 | BLOCKED（未授权） | 仅生成迁移文件并在测试库验证；未对开发库执行 |

---

## 18. 尚未完成的功能

- 真实 DeepSeek M7 调用与真实语义准确率评估、误报/漏报校准。
- Android 真机/模拟器工作台联调（点击采纳/修改/忽略、证据展示、分页、网络异常实机验证）。
- 开发数据库迁移执行（`projects.0001`、`tasks.0003`、`external_messages.0003`）。
- 消息级 embedding/Qdrant 语义索引与 outbox（当前历史消息检索为 PostgreSQL 关键词；记忆向量检索已复用）。
- Android 项目 CRUD 页面与完整后端任务详情/状态流转 UI；现有 ProjectsScreen/本地演示任务与后端数据源尚未统一。
- 附件二进制内容理解、企业加密消息处理。
- OpenAPI 快照 `docs/api/openapi.yaml` 未重新生成（需运行 drf-spectacular 后更新）。
- 并发 worker 压测、真实多进程部署验证。

---

## 19. 已知风险

| 风险 | 说明 | 缓解 |
| --- | --- | --- |
| 模型抽取质量未知 | 仅用固定 Fake 输出验证管线 | 严格 Schema/证据校验/置信度调整；真实调用前先用固定脱敏样本评估 |
| 置信度阈值需校准 | 当前默认 0.80/0.55 未经真实样本调优 | 配置化环境变量，评估集可扩展 |
| 忽略抑制基于规范化标题语义键 | 同标题不同事项可能被误抑制 | 项目/负责人参与语义键；用户可重新采纳；后续引入更细语义 |
| 并发与成本 | 多会话同时分析可能消耗额度 | 单活跃任务/批次合并/预算/重试上限；未做真实并发压测 |
| Android 数据源并存 | 任务页仍保留本地演示任务，ProjectsScreen 仍为演示数据 | UI 明确标注“后端 AI 任务”/项目动态走真实接口；后续统一 |
| 历史消息检索召回有限 | 未建消息向量索引 | 复用关键词+记忆向量；文档记录限制 |

---

## 20. 后续建议

1. 获授权后在独立测试账号上运行真实 DeepSeek 对固定脱敏样本（18+ 场景）评估并校准阈值。
2. 在隔离环境执行开发库迁移并验证回滚，再连接 Android 真机联调工作台全流程。
3. 统一 Android 任务页/项目页数据源，去掉本地演示任务/项目与真实后端的并存。
4. 增加消息级 embedding outbox 与 Qdrant 语义检索；为分析任务补充管理/监控命令与指标。
5. 重新生成并提交 `docs/api/openapi.yaml`；补充 Android instrumented/Robolectric 交互测试。

---

## 状态标记汇总

| 功能 | 状态 |
| --- | --- |
| 消息预处理/过滤/编辑撤回 | IMPLEMENTED, UNIT_TESTED, INTEGRATION_TESTED |
| 增量上下文构建/调度/重试/恢复 | IMPLEMENTED, UNIT_TESTED, INTEGRATION_TESTED |
| 混合检索/记忆复用/降级 | IMPLEMENTED, UNIT_TESTED, INTEGRATION_TESTED（真实 Qdrant/ONNX 沿用既有 E2E 报告；M7 链路未真实调用） |
| 多消息理解/Schema/置信度/证据 | IMPLEMENTED, UNIT_TESTED, MOCK_TESTED |
| 项目建议关联/任务候选生命周期/反馈 | IMPLEMENTED, UNIT_TESTED, INTEGRATION_TESTED |
| 记忆候选联动 | IMPLEMENTED, UNIT_TESTED, INTEGRATION_TESTED |
| 后端 API（分析/洞察/候选/反馈/overview/project-feed/projects） | IMPLEMENTED, UNIT_TESTED, INTEGRATION_TESTED |
| Android 工作台/仓库/DTO/格式 | IMPLEMENTED, UNIT_TESTED（JVM）, 编译通过；DEVICE_TESTED 未执行 |
| 18 场景评估集 | IMPLEMENTED, MOCK_TESTED（非真实模型） |
| 真实 DeepSeek 验证 | BLOCKED / NOT_IMPLEMENTED |
| 真实钉钉 M7 端到端 | BLOCKED |
| 开发库迁移 | BLOCKED（等待授权） |
| Android 真机交互 | NOT_IMPLEMENTED / NOT_VERIFIED |
