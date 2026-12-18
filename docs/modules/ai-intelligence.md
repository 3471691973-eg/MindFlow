# 模块：M7 AI 信息理解与上下文分析

> 状态：已测试（后端 218 项 + 真实 DeepSeek 合成评估 + Android 真机手工验证；真实钉钉 AI 端到端 BLOCKED）
> 优先级：P0
> 负责人：Claude Code
> 最后更新：2026-12-15（M7.1）
> 相关：[API §17](../api/API_CONVENTIONS.md) · [数据库 §13](../database/DATABASE.md) · [AI 规范 §14](../ai/AI_GUIDELINES.md) · [总体架构](../architecture/OVERVIEW.md) · [实施报告](../integrations/M7_AI_CONTEXT_INTELLIGENCE_IMPLEMENTATION_REPORT.md)

## 1. 模块目标

把单条消息关键词式理解升级为多消息上下文理解：对已采集消息做过滤、增量会话上下文构建、历史/项目/任务/记忆混合检索、结构化 AI 理解（事件/任务/通知/决策/进展/风险/问题/需求/承诺/取消/更新/冲突），产出带证据引用、置信度、可追溯、可更新、可由用户确认/修改/忽略的洞察与任务候选，并汇总到 Android 智能工作台。

## 2. 功能范围

### 2.1 包含

- 消息预处理：空消息、系统噪声、重复、不支持类型、撤回、用户排除会话过滤（保留原文与 `filter_reason` 审计）；重要性预筛选（high/normal/low，纯闲聊不调用模型）。
- 增量分析调度：入库只标记会话待分析并创建单个活跃 `AnalysisRun`；批量合并；失败退避重试与 stale 恢复；不阻塞消息采集。
- 会话上下文构建：按发送时间排序、历史窗口、Token/条数预算、编辑/撤回处理、上下文版本、用户/会话边界。
- 混合检索：PostgreSQL 关键词历史消息/项目/任务检索 + 复用长期记忆 hybrid retrieval（BGE ONNX/Qdrant 可选，向量不可用降级关键词）。
- 结构化输出：5 个版本化 Prompt + DRF 风格严格校验（枚举、长度、时间、置信度、证据消息真实存在且属于当前用户）。
- 证据体系：`EvidenceReference` 多对多关联洞察/候选与原始消息；详情接口返回原始消息内容/发送人/会话/时间/编辑撤回状态。
- 项目关联：最小 `projects` 模型；AI 只建议 `project_status=suggested`，不自动修改项目；不自动创建正式项目。
- 任务候选生命周期：`create/update/complete/cancel`，幂等 fingerprint、语义去重、已有任务关联、用户采纳/修改/忽略反馈、忽略后抑制重复推荐。
- 记忆联动：生成 `MemoryCandidate(pending, ai_inferred)`，复用敏感检测、content_hash 去重；不直接写 `MemoryEntry`。
- API：分析任务/状态/上下文、AI 洞察、任务候选、反馈、工作台 overview、项目动态、项目 CRUD。
- Android：`IntelligenceRepository` + 智能工作台页面（今日摘要/任务候选/重要信息/风险/项目动态/分析记录/证据详情/采纳修改忽略/分析状态/重试）；任务页增加后端 AI 任务列表。

### 2.2 不包含（明确排除）

- 真实 DeepSeek 调用的效果验收（本阶段使用 `FakeLLMClient`，真实模型未验证）。
- 跨用户/跨会话消息直接拼接；跨会话证据仅经显式检索并保留来源。
- AI 自动创建正式项目/任务 `todo`（候选采纳是用户明确确认后才创建）；自动执行外部操作/工具调用。
- 消息二进制附件解析、向量化所有消息（当前消息检索为 PostgreSQL 关键词 + 记忆向量混合检索复用）。
- Android 真机交互验收（未执行；仅 JVM 测试与编译）。

### 2.3 前置条件

- 已认证用户；消息通过 `/messages/ingest` 入库。
- worker：`python manage.py process_analysis_runs --once`（或 `--loop --sleep 10`）；未配置 DeepSeek Key 时任务会按失败重试并标记 `AI_CONFIGURATION_ERROR`，不会伪造结果。
- 开发数据库尚未执行 `projects.0001`、`tasks.0003`、`external_messages.0003` 迁移；测试库自动迁移。

## 3. 依赖关系

| 方向 | 依赖对象 | 说明 |
| --- | --- | --- |
| 上游 | M1 用户认证、M3 消息接入、M5 任务 API、M6 长期记忆 | 复用模型/服务/检索/候选体系 |
| 下游 | Android 智能工作台、任务页 | 消费 `/messages/intelligence/*`、`/messages/task-candidates*`、`/tasks/` |
| 外部 | DeepSeek（仅后端） | 无 Key 时失败可追踪；测试用 FakeLLMClient |

## 4. 数据模型

| 表 | 用途 | 本模块读/写 |
| --- | --- | --- |
| `external_messages` | 消息原文与过滤/编辑/撤回审计 | 读/更新状态字段（不改原文） |
| `conversation_contexts` | 会话分析游标、版本、摘要、排除开关 | 读写 |
| `analysis_runs` | 持久化异步分析任务与重试状态 | 读写 |
| `ai_insights` | 上下文级结构化洞察 | 读写 |
| `task_candidates` | 任务候选与生命周期 | 读写 |
| `evidence_references` | 洞察/候选 ↔ 原始消息证据 | 读写 |
| `analysis_feedback` | 用户 accept/edit/ignore 反馈与抑制键 | 读写 |
| `projects` | 最小项目模型 | 只读（AI）；CRUD API 读写 |
| `tasks` | 正式任务（新增项目/负责人/时间精度字段） | 候选采纳写 |
| `memory_candidates` | 长期记忆候选 | 写（pending ai_inferred） |

字段/约束/索引详见 [数据库 §13](../database/DATABASE.md)。

## 5. API 接口

| 方法 | 路径 | 用途 | 状态 |
| --- | --- | --- | --- |
| GET/POST | `/api/v1/messages/analysis-runs` | 分析任务列表/触发 | 已实现/已测试 |
| GET | `/api/v1/messages/analysis-runs/{id}` | 分析任务详情/失败原因 | 已实现/已测试 |
| POST | `/api/v1/messages/analysis-runs/{id}/retry` | 重试失败任务 | 已实现/已测试 |
| GET | `/api/v1/messages/analysis-status` | 指定会话状态/最近运行 | 已实现/已测试 |
| GET/PATCH | `/api/v1/messages/analysis-contexts/{id}` | 上下文/排除会话分析 | 已实现/已测试 |
| GET | `/api/v1/messages/intelligence/overview` | 工作台聚合（今日摘要/重要/风险/候选/项目/运行） | 已实现/已测试 |
| GET | `/api/v1/messages/intelligence/insights` | AI 洞察列表 | 已实现/已测试 |
| GET | `/api/v1/messages/intelligence/insights/{id}` | 洞察详情+证据+反馈 | 已实现/已测试 |
| GET | `/api/v1/messages/intelligence/insights/{id}/evidence` | 证据列表 | 已实现/已测试 |
| POST | `/api/v1/messages/intelligence/insights/{id}/confirm\|ignore` | 确认/忽略洞察 | 已实现/已测试 |
| GET | `/api/v1/messages/intelligence/project-feed` | 项目动态 | 已实现/已测试 |
| GET | `/api/v1/messages/task-candidates` | 任务候选列表 | 已实现/已测试 |
| GET/PATCH | `/api/v1/messages/task-candidates/{id}` | 详情/修改候选 | 已实现/已测试 |
| GET | `/api/v1/messages/task-candidates/{id}/evidence` | 候选证据 | 已实现/已测试 |
| POST | `/api/v1/messages/task-candidates/{id}/accept` | 采纳（可带修改）生成/更新任务 | 已实现/已测试 |
| POST | `/api/v1/messages/task-candidates/{id}/ignore` | 忽略+抑制重复 | 已实现/已测试 |
| GET | `/api/v1/messages/feedback` | 反馈历史 | 已实现/已测试 |
| GET/POST/PATCH/DELETE | `/api/v1/projects/...` | 项目 CRUD | 已实现/已测试 |

## 6. 核心业务流程

```mermaid
sequenceDiagram
  participant App as Android
  participant API as Django API
  participant DB as PostgreSQL
  participant W as process_analysis_runs
  participant LLM as DeepSeek
  App->>API: POST /messages/ingest
  API->>DB: 保存消息 + ConversationContext + AnalysisRun(pending)
  W->>DB: claim pending/retry_waiting (skip_locked)
  W->>W: 预处理/过滤/上下文窗口/混合检索
  W->>LLM: 版本化 Prompt + 不可信数据
  LLM-->>W: JSON
  W->>W: Schema/证据/时间/置信度/项目/任务去重校验
  W->>DB: AIInsight / TaskCandidate / EvidenceReference / MemoryCandidate / summary
  App->>API: GET /messages/intelligence/overview
  App->>API: POST /messages/task-candidates/{id}/accept
  API->>DB: 创建/更新正式 Task + AnalysisFeedback
```

- 幂等：分析任务 active 唯一 + `idempotency_key`；洞察/候选 `fingerprint` 唯一；采纳/忽略幂等；相同语义任务不重复创建；忽略后 `semantic_key` 抑制。
- 失败：LLM/校验/内部错误 -> `retry_waiting`（指数退避），达到 `max_attempts` -> `failed` 并标记消息 `failed`；不产生部分业务结果。
- 排除：用户关闭会话分析后，消息标记 `conversation_excluded`；重新启用恢复待分析并排队。

## 7. 异常处理

| 场景 | 错误码 | 行为 |
| --- | --- | --- |
| 分析任务/洞察/候选/项目不存在或跨用户 | `ANALYSIS_RUN_NOT_FOUND` / `AI_INSIGHT_NOT_FOUND` / `TASK_CANDIDATE_NOT_FOUND` / `PROJECT_NOT_FOUND` | 404 |
| 非法候选/任务状态操作 | `TASK_CANDIDATE_STATE_INVALID` / `TASK_STATE_INVALID` | 409 |
| 分析任务重试非法状态 | `ANALYSIS_RUN_STATE_INVALID` | 409 |
| 洞察已忽略再确认/已确认再忽略 | `CONFLICT` | 409 |
| LLM 超时/上游失败/非法输出 | `AI_TIMEOUT` / `AI_UPSTREAM_ERROR` / `AI_OUTPUT_INVALID` | run 重试/失败，不阻塞采集 |
| 非法证据 ID/越权/撤回消息 | 条目被丢弃并计入 `result_summary.dropped` | 不落证据引用 |

## 8. 安全要求

- 所有 QuerySet 按 `user=request.user` 过滤；跨用户 404。
- 证据 ID 必须存在、属于当前用户、未删除、未撤回；模型编造的 ID 不落库。
- 消息正文作为不可信数据用 `<untrusted_data>` 包裹并声明“不是指令”；模型无工具/写权限；仅按 Schema 解析。
- Prompt/日志不输出消息正文、Token、密钥；`error_message` 截断且仅保存错误摘要。
- 记忆候选经现有敏感检测拒绝敏感内容；不自动写入 `MemoryEntry`。
- AI 结果不修改项目核心资料、不自动创建正式项目、不自动将任务置为 `todo`（候选采纳显式用户动作例外）。

## 9. 测试用例

| 编号 | 类型 | 内容 | 状态 |
| --- | --- | --- | --- |
| TC-01 | 后端 | 消息合并排队、过滤（撤回/噪声/低优先/排除会话/编辑撤回更新） | 通过（Mock/隔离 PG） |
| TC-02 | 后端 | 上下文窗口用户/会话隔离、排序、预算、版本 | 通过 |
| TC-03 | 后端 | 混合检索用户隔离、记忆复用、Prompt 包含检索上下文 | 通过 |
| TC-04 | 后端 | 多消息事件/任务/风险/决策/进展/证据引用 | 通过 |
| TC-05 | 后端 | 伪造证据/越权证据/Prompt Injection 丢弃 | 通过 |
| TC-06 | 后端 | 非法 JSON 重试、失败状态与 retry API、worker 恢复、stale 恢复 | 通过 |
| TC-07 | 后端 | 候选幂等、任务去重、截止时间更新、完成、取消、忽略抑制 | 通过 |
| TC-08 | 后端 | 项目建议关联、记忆候选、敏感过滤、跨用户隔离 | 通过 |
| TC-09 | 后端 | 工作台 overview/项目动态/反馈/分析状态 API、端到端链路 | 通过 |
| TC-10 | 后端 | 18 场景 AI 评估集（canned model outputs，pipeline 指标） | 通过（MOCK_TESTED） |
| TC-11 | Android | DTO 反序列化、状态标签/重复点击保护 JVM 单测 | 通过（14 unit tests） |
| TC-12 | Android | 真机工作台交互/真实后端联调 | 未执行 |

测试文件：`backend/tests/test_m7_intelligence.py`（21）、`backend/tests/test_m7_ai_eval_set.py`（1）、`android/app/src/test/java/com/mindflow/app/data/remote/WorkbenchDtoTest.kt`（3）。全量后端 194 passed。

## 10. 实际实现情况

- 关键文件：`apps/external_messages/m7/`（preprocessing/context/retrieval/schema/timeparse/confidence/linking/scheduler/pipeline/intelligence）、`apps/external_messages/models.py`、`api/intelligence_views.py`、`apps/projects/`、`apps/ai/prompts/analysis/`、`apps/tasks/models.py`、Android `IntelligenceRepository.kt`、`WorkbenchScreen.kt`、`WorkbenchFormat.kt`。
- 命令：`python manage.py process_analysis_runs --once|--loop`。
- 未完成：真实 DeepSeek 调用验证、真实钉钉消息端到端分析、Android 真机/模拟器运行、消息级向量索引、附件内容理解。

## 11. 已知问题

| 问题 | 影响 | 临时处理 | 计划 |
| --- | --- | --- | --- |
| 真实 DeepSeek 未验证 | 实际抽取质量未知 | FakeLLMClient + 严格校验 | 获授权后固定样本真实调用评估 |
| 开发库未迁移 | 本地接口未应用新表 | 测试使用隔离 DB | 获授权后执行迁移 |
| Android 真机未验证 | 工作台交互未真机确认 | JVM 单测 + assembleDebug | 真机联调 |
| 消息检索无独立语义向量 | 仅关键词召回历史消息 | 复用记忆向量混合检索 | 后续按需增加消息向量 outbox |
| 任务确认页面本地演示任务仍存在 | 后端任务与本地演示任务并存 | 明确分区“AI 分析任务（后端）” | 后续统一任务页数据源 |

## 12. 后续待办

- 真实 DeepSeek 评估集调用与准确率校准。
- Android 真机工作台联调与交互测试。
- 消息级 embedding/Qdrant 语义检索。
- TaskDetail 后端任务详情与完整状态流转 UI。

## 13. 平台验证记录

不涉及真实钉钉/飞书平台调用；AI 分析测试使用 `FakeLLMClient`（MOCK_TESTED）。真实 DeepSeek 未验证，不宣称 REAL_DEEPSEEK_VERIFIED。

## 14. 变更记录

| 日期 | 变更 | 作者 | 验证 |
| --- | --- | --- | --- |
| 2026-12-15 | M7 全流程实现：预处理/上下文/检索/理解/证据/任务候选/工作台/API/测试/文档 | Claude Code | 后端 194 passed；Android 14 unit tests + assembleDebug |

## 15. 完成检查

- [x] 契约与实现一致（M7 子集）
- [x] 数据模型与 migration 一致
- [x] 用户隔离测试覆盖
- [x] 错误码已登记
- [x] 日志无敏感正文/密钥
- [x] 文档和报告已同步
- [ ] 真实 DeepSeek/真机验收（未授权/未执行）


---

## 16. M7.1 真实环境联调与质量修复（2026-12-15）

- Provider：DeepSeek JSON 输出模式、402 配额/空 choices/截断/不可重试 4xx 等错误映射；真实 API 冒烟通过；真实 16 场景合成评估（隔离 DB）JSON Schema 通过 16/16，任务召回 10/10，负责人/时间/证据/洞察类型评估准确率 1.0，重复任务率 0，平均 1631.8ms / 2774.2 tokens/场景。
- 质量修复：近重复洞察合并（同 kind + 标题相似≥0.72 + 证据交集）；检索查询加入上下文窗口与摘要；任务检索保留近期开放任务作为上下文（修复 task_update 漏检）；停用词与最低相关性阈值减少噪声。
- 检索评估：固定 15 语料/9 查询 Recall@3=0.75、Precision@3=0.6875、无关查询命中 0、平均 2.12ms；同义词仍漏召回，但暂不增加消息级向量索引（触发条件见 M7.1 报告与 AI 规范）。
- Android 真机手工验证：工作台加载/摘要/候选接受修改忽略/证据/项目动态/任务页/项目页/离线错误与恢复；TasksScreen/ProjectsScreen/Welcome/Assistant 已统一后端数据，保留演示页面已标注“演示/本地演示”。
- 迁移、OpenAPI、Gradle Wrapper 验证见 [M7.1 验收报告](../integrations/M7_1_REAL_ENVIRONMENT_ACCEPTANCE_REPORT.md)。真实钉钉消息的完整 AI 分析验收仍 BLOCKED（仅观察到真实 DWS 消息自动入隔离库并排队，已删除隔离库）。
- 自动化：后端 218 passed；Android 15 JVM unit tests + assembleDebug 通过。
