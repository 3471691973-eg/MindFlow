# M8 实施基线（Baseline）

> 日期：2026-12-15
> 依据：`docs/release/M7_3_FINAL_ACCEPTANCE_REPORT.md`、`docs/architecture/CONVERSATION_AUTHORIZATION.md`、`docs/integrations/M7_3_*`、`docs/deployment/M7_3_*`、`docs/release/M7_3_*`、`CLAUDE.md`、`AGENTS.md`、`docs/README.md` 以及当前仓库代码/Agent Memory。所有路径均已实际存在并核对。

## 1. 当前实际架构（可直接复用）

- 后端：Django 5.2.20 + DRF 3.18.3，PostgreSQL 16（psycopg 3），JWT 认证（`apps.users`），统一错误信封与错误码（`apps.common`），drf-spectacular OpenAPI。
- 消息域：`apps.external_messages`（消息/来源/同步记录/授权/审计/M7 分析模型）与 `apps.external_messages/m7/*`（pipeline、scheduler、retrieval、授权、LLM 结构化分析）。
- 项目/任务：`apps.projects`（Project）、`apps.tasks`（Task；状态 suggested/todo/doing/done/cancelled，client_request_id 幂等，证据关联）。
- 记忆：`apps.memory`（MemoryEntry/MemoryProfile/Settings 等；`apps.memory.services.retrieval.retrieve` 关键词+可选向量混合检索；敏感/遗忘机制由 `never_mention`/`memory_off` 等控制）。
- AI：`apps.ai.llm`（`get_llm_client()` → `DeepSeekClient`；`LLMMessage`/`LLMResponse`；JSON mode；超时/配额/上游错误分类）。Prompt 位于 `apps/ai/prompts`。
- 异步执行：DB-backed durable job 模式已有先例（`process_analysis_runs`、`process_memory_extraction_jobs`、`process_memory_operations` 等 management command + PostgreSQL 状态/重试/租约逻辑；无 Celery/Redis 强依赖）。M8 沿用该模式新增 AgentJob 表 + `run_agent_worker`。
- Android：Kotlin + Jetpack Compose + Navigation + MVVM StateFlow；Retrofit + kotlinx.serialization（`MindFlowApis`）；Room v4；WorkManager（DWS Outbox）；手动依赖注入在 `MindFlowApplication`（**实际未使用 Hilt**，基线发现该差异；M8 复用现有手动 DI 结构，不引入 Hilt 以免破坏现有应用/测试）。测试：JUnit4 + Robolectric 4.18.1 + Compose UI Test 1.11.4。

## 2. 可复用模型与服务

| 已存在 | M8 复用方式 |
| --- | --- |
| `Project` | Project 工具与 Context Builder 只读/项目范围过滤；不新建项目系统 |
| `Task` | Task 工具复用现有字段/状态转换/`client_request_id` 幂等；不新建任务系统 |
| `ExternalMessage` + `ConversationAuthorization` | Context Builder 检索证据后，必须逐条校验来源为会话渠道时 `is_ai_analysis_allowed`（M7.3 语义：AI 分析权限隐含上传与采集），无授权消息绝不进入模型上下文 |
| `m7.retrieval.retrieve_evidence` | 消息/项目/任务/记忆检索基础；M8 Context Builder 在其上做授权过滤与来源引用 |
| `apps.memory.services.retrieval.retrieve` | Agent 上下文记忆检索；读取 `never_mention`/关闭模式由现有服务处理 |
| `get_llm_client()` | Planner / Replanner 唯一模型调用入口，复用 DeepSeek JSON mode 与错误分类 |
| `AppError`/错误码/分页/认证 | Agent API 保持统一响应/错误格式与用户隔离 |
| DWS/消息授权 API | 原样保留，不修改语义；不与 Agent Tool Grant 合并 |

## 3. 已存在 Android 结构

- `MindFlowApplication` 创建 `MindFlowRepository`、`DwsSyncRepository`、`IntelligenceRepository`；`MindFlowViewModel` 转发状态；`MindFlowApp` 使用 Navigation Compose + 抽屉菜单。
- 既有页面：Assistant/Workbench/Messages/Tasks/TaskDetail/Projects/DWS/Profile/Settings 及演示页 Approvals/Execution/Delivery。
- 既有测试：`AndroidUiAutomationTest`（21 Compose UI）、`DwsSyncRepositoryPermissionTest`（7）、DTO/格式/Mapper/Mock 测试，共 46。
- M8 新增：`AgentRepository`、DTOS + Retrofit `AgentApi`、`AgentCenterScreen`（含首页/目标创建/计划查看/运行详情/审批/工具权限/设置/Kill Switch 的标签式 UI + 纯可测试 `AgentCenterContent`）、ViewModel 入口、路由与抽屉入口、Compose UI 测试与 Repository 测试；不改动既有 M7 页面行为。

## 4. M8 需新增模块

```text
backend/apps/agent/
├── models.py / migration 0001
├── schema.py            # 轻量 JSON Schema 校验（无新依赖）
├── policies.py          # AgentPolicy/ToolGrant/风险/审批/预算判断
├── context.py           # 授权上下文构建（项目/任务/证据/记忆/来源引用）
├── planner.py           # 结构化计划生成 + Validator + Replanner
├── tools/
│   ├── registry.py      # 内置工具定义与同步
│   ├── executor.py      # 参数校验、权限、审批、超时/输出限制、执行、脱敏
│   ├── workspace.py     # 安全路径解析/文档与工作区文件操作
│   ├── builtins.py      # project/task/document/workspace/test/git 只读工具
├── runtime/
│   ├── state_machine.py # Run/Step 合法状态转换
│   ├── runtime.py       # 自主循环、观察评估、重试、重规划、预算、取消、恢复
│   └── jobs.py          # DB-backed AgentJob 领取/租约/心跳/回收
├── approvals.py         # 审批创建/批准/拒绝/过期/哈希绑定
├── events.py            # 有序事件记录（脱敏）
├── api/views.py, urls.py
└── management/commands/{run_agent_worker,run_agent_triggers,evaluate_agent}.py
```

新增数据库表：AgentProfile、AgentPolicy、ToolDefinition、ToolGrant、AgentRun、AgentPlan、AgentStep、ToolExecution、ApprovalRequest、AgentEvent、AgentJob、AgentTrigger（新迁移 `agent.0001`；**不自动迁移开发库**）。

## 5. 直接阻塞项与边界

- 无代码级阻塞；M8 全部可在现有技术栈内实现。
- 外部阻塞沿用 M7.3：真实钉钉 E2E 未授权（M8 不扩大任何真实会话权限、不使用真实聊天做自动化测试）、真机安装需用户确认（M8 Android 验证以 Robolectric Compose/Repository 测试 + 构建为主，真机标记未验证）、开发库迁移需批准、正式签名/真实域名未提供。
- 真实 DeepSeek 合成场景评测按 M8 任务书要求使用现有 Provider（仅合成数据），与 Mock/Fake 测试分开统计。
- 边界：不重写 M7 消息/记忆/任务/授权系统；不引入 LangChain/AutoGen 等框架；不添加 Hilt/Celery/新大型依赖；所有工具执行经 Policy Engine 与 ToolGrant，消息授权不等于工具执行授权；默认拒绝未授权工具。
- Git：不 commit/push/tag；保留全部未提交修改。
