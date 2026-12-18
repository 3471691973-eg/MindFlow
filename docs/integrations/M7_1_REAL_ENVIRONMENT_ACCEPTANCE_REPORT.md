# MindFlow M7.1 验收报告：真实环境联调、质量修复与产品一致性

> 日期：2026-12-15
> 范围：`backend/`、`android/`、`docs/`、`.claude/skills/`
> 结论：**CONDITIONAL PASS** — 代码实现、自动化回归、隔离真实 DeepSeek 评估、隔离数据库迁移验证、OpenAPI 快照、Gradle Wrapper 与 Android 真机（vivo V2196A / Android 15）工作台/任务/项目交互均已完成并记录证据；真实钉钉消息从采集到 AI 分析的完整端到端闭环未执行（隐私/范围限制，标记 BLOCKED），Android Instrumented Tests 未建立。
> 未执行 git commit / push，未对现有开发数据库执行 migrate。

---

## 1. 执行摘要

### 1.1 本次完成了什么

1. **G1 代码定向审查**：逐项检查 M7 后端/Android 代码，发现并修复：
   - DeepSeek Provider 缺少 `finish_reason`/空 `choices`/402 配额处理与 JSON 输出模式；
   - 真实评估发现模型重复输出相似洞察（decision/risk/progress）缺少近重复合并；
   - 真实评估发现“截止时间修改”场景因任务检索最低分数阈值过滤掉已有任务，导致模型看不到目标任务；
   - Android 候选确认/忽略后会误弹出详情对话框；
   - Welcome/Assistant 页面仍显示本地 Mock 任务/事件；TasksScreen/ProjectsScreen 仍为演示数据；
   - Gradle Wrapper 指向 `D:/MindFlow-cache` 私有路径；
   - OpenAPI 生成存在 173 个错误（大量 APIView 缺少 schema 注解）。
2. **G2 DeepSeek 真实联调与异常测试**：完善 Provider 错误语义与 JSON 模式；新增 17 项 Provider 自动化测试；在隔离数据库 + 合成消息上真实调用 DeepSeek 完成 16 场景评估（含一次全量迭代后重跑）；真实调用未使用任何真实用户数据。
3. **G3 真实钉钉消息链路**：真机保留的 DWS 原生桥/授权会话可用；观察到设备 DWS Outbox 自动向隔离测试后端上报了 1 个会话 50 条消息并创建 `AnalysisRun(pending)`；**未对真实聊天内容调用 DeepSeek**，隔离数据库已删除；完整 `真实钉钉→AI→Android` 标记 BLOCKED/部分验证。
4. **G4 数据库迁移/回滚**：在独立 PostgreSQL 数据库上完成“旧结构 + 旧数据 → 最新结构 → 回滚旧结构（保留旧数据）→ 重新迁移”验证；开发数据库保持未迁移状态（只读检查）。
5. **G5 Android 真机验证**：在 vivo V2196A / Android 15 上覆盖登录、Welcome、Assistant、智能工作台、任务候选接受/修改/忽略、证据详情、任务页（列表/详情/证据/完成）、项目页（列表/动态/证据）、网络失败提示与恢复；验证前后端状态一致。流程与踩坑沉淀为项目技能 `.claude/skills/mindflow-device-verification/SKILL.md`。
6. **G6 数据源统一**：TasksScreen / ProjectsScreen 改为纯后端数据；WelcomeScreen / AssistantScreen 改为后端 overview/候选/项目数据；其余保留的演示页面在导航与页面中明确标注“（演示）/本地演示数据”。
7. **G7 检索召回评估**：建立固定语料基准，修复低分噪声、停用词、上下文查询缺省与未完成任务上下文；记录 Recall/Precision/延迟，并给出暂不引入消息向量索引的评估依据。
8. **G8 OpenAPI**：补齐全部视图 schema 注解，生成 `docs/api/openapi.yaml`（0 errors，8 个枚举命名 warning），新增 `openapi_snapshot` 生成/校验命令并通过一致性检查。
9. **G9 Gradle Wrapper**：改为官方 `https://services.gradle.org/distributions/gradle-8.14.5-bin.zip`，验证官方 Wrapper 下载并运行 Gradle 8.14.5 / JDK 21。
10. **G10 回归与技能沉淀**：全量后端测试、Android 单测/构建通过；新增 `.claude/skills/mindflow-regression-check/SKILL.md`；完成文档与 Agent Memory 更新。

### 1.2 当前系统是否可以实际使用

- 隔离后端 + 隔离数据库 + 合成消息 + 真实 DeepSeek 下，M7 链路**可实际运行**：消息入库→分析任务→上下文/检索→真实模型输出→校验→洞察/候选/证据→Android 设备展示与用户确认/修改/忽略→正式任务。
- 正式开发库尚未迁移，真实钉钉消息的 AI 分析未验收；不可直接宣称生产可用。

### 1.3 真实环境验证摘要

| 验证项 | 结果 |
| --- | --- |
| REAL_DEEPSEEK_VERIFIED | ✅ 真实 API 已调用（Provider 冒烟 + 16 场景合成评估最终全量；见 §4/§5） |
| REAL_DINGTALK_VERIFIED | ⚠️ 部分/BLOCKED：真机 Native DWS 会话与 Outbox 真实消息自动入隔离库 50 条并排队 `AnalysisRun`，未对真实聊天运行 DeepSeek 分析，未完成最终 AI/Android 展示；隔离库已删除 |
| DEVICE_TESTED | ✅ 手工 adb 真机验证（vivo V2196A Android 15，非 Instrumented 自动化）；见 §4 |
| DATABASE_MIGRATION_VERIFIED | ✅ 隔离 PG：旧结构/数据→最新→回滚→重迁；开发库未动 |
| OPENAPI_VERIFIED | ✅ `openapi_snapshot --check` 通过；0 errors / 8 warnings |
| GRADLE_WRAPPER_VERIFIED | ✅ 官方 URL 下载并运行 Gradle 8.14.5（Windows/JDK21）；Linux/macOS 未实机执行 |
| MOCK_TESTED | ✅ FakeLLMClient 场景与异常测试全量通过 |

---

## 2. 代码修改清单

### 2.1 后端新增 / 修改

| 文件 | 修改目的 |
| --- | --- |
| `apps/ai/llm/base.py` | `LLMResponse.finish_reason`、`LLMQuotaExceeded(AI_QUOTA_EXCEEDED)`、Protocol `json_mode` |
| `apps/ai/llm/deepseek.py` | JSON 输出模式；402 配额；4xx 非重试；空 choices/空内容/`finish_reason=length/content_filter` 精确错误映射；兼容原有重试 |
| `apps/ai/llm/__init__.py` | 导出新异常 |
| `config/settings/base.py` | 新增 `M7_ANALYSIS_JSON_MODE` 配置 |
| `apps/external_messages/m7/pipeline.py` | 启用 JSON 模式；近重复洞察合并（kind+标题相似度≥0.72+证据交集）；上下文/摘要加入检索查询；置信度计算顺序修复 |
| `apps/external_messages/m7/retrieval.py` | 停用词与最低相关性阈值；未完成任务上下文保留（最多 5 条近期开放任务）；减少无关召回 |
| `apps/external_messages/management/commands/evaluate_m7_analysis.py` | 新增固定 16 场景真实/合成 M7 评估命令（要求 `--real`，输出 JSON 指标，自动清理合成用户） |
| `apps/tasks/serializers.py` | `TaskSerializer.project_name`、`TaskEvidenceResponseSerializer` |
| `apps/tasks/api/views.py`、`urls.py` | 新增 `GET /tasks/{id}/evidence`；补全 OpenAPI 注解；任务列表 `select_related("project")` |
| `apps/external_messages/serializers.py` | M7 响应/请求/明细/overview/project-feed/evidence/accept 等 OpenAPI serializer；Schema 字段类型注解 |
| `apps/external_messages/api/views.py`、`intelligence_views.py` | 为全部 APIView 补 `@extend_schema` 与 operation_id；修复 OpenAPI schema generation 错误 |
| `apps/projects/api/views.py`、`urls.py` | OpenAPI 注解；移除重复 `/projects/{id}` 无斜杠路由 |
| `apps/common/management/commands/openapi_snapshot.py` | 新增 OpenAPI 生成与 `--check` 一致性检查命令 |
| `tests/fakes.py` | FakeLLMClient 支持 `json_mode` 参数并记录 |
| `tests/test_m7_deepseek_provider.py` | 新增 17 项 Provider 异常/JSON 模式测试 |
| `tests/test_m7_intelligence.py` | 新增任务证据/项目名、OpenAPI 校验、评估命令保护、近重复洞察合并、开放任务检索等测试 |
| `tests/test_m7_retrieval_quality.py` | 新增固定语料检索质量基准测试与指标输出 |
| `docs/api/openapi.yaml` | 重新生成 OpenAPI 快照 |

### 2.2 Android 新增 / 修改

| 文件 | 修改目的 |
| --- | --- |
| `data/remote/dto/ApiDtos.kt` | `BackendTaskDto.project_name`；TaskEvidence/TaskCreate/TaskUpdate/ProjectCreate DTO |
| `data/remote/MindFlowApi.kt` | 项目创建、任务详情/新建/更新/完成/确认/证据 API |
| `data/repository/IntelligenceRepository.kt` | 项目加载/创建与错误状态；后端任务列表/详情/证据/新建/状态流转/完成/确认；动作不再误弹详情 |
| `ui/MindFlowViewModel.kt` | 暴露上述项目/任务操作 |
| `ui/screens/TasksScreen.kt` | **完全改为后端正式任务**（列表/筛选/刷新/新建/详情/证据/开始/暂停/完成/取消/状态提示）；移除本地演示任务 |
| `ui/screens/ProjectsScreen.kt` | **完全改为后端项目**（列表/刷新/新建/项目动态弹窗：洞察/候选/任务/证据）；移除 MockData/Aurora 硬编码 |
| `ui/screens/WelcomeScreen.kt` | 今日待办改为后端 `overview.task_candidates` 与计数，显示“数据来源：后端 AI 分析任务候选（非本地演示数据）”与空/错误状态 |
| `ui/screens/AssistantScreen.kt` | 问候语/项目过滤/候选计数改为后端 overview；快捷入口“打开智能工作台”替代 Mock MF-2041 |
| `ui/screens/EventsScreen.kt` | 顶部明确标注本地演示数据非后端真实消息 |
| `ui/MindFlowApp.kt` | 保留的演示页面标题/抽屉入口标注“（演示）/本地演示” |
| `util/WorkbenchFormat.kt` | 新增项目状态标签；既有标签/防重复点击工具 |
| `test/.../WorkbenchDtoTest.kt` | 新增任务/证据/创建请求/项目状态解析与标签测试（总 JVM 单测 15） |
| `gradle/wrapper/gradle-wrapper.properties` | 官方 Gradle 8.14.5 分发包 URL，移除本地绝对路径 |
| `.claude/skills/mindflow-device-verification/SKILL.md` | 真机验证流程、vivo IME 输入坑、adb reverse、隔离后端/隐私注意事项 |
| `.claude/skills/mindflow-regression-check/SKILL.md` | 回归/迁移/OpenAPI/Android/DeepSeek 评估命令清单 |

### 2.3 文档更新

`README.md`、`AGENTS.md`、`CLAUDE.md`、`.cursor/rules/mindflow.mdc`、`docs/README.md`、`docs/MVP_ROADMAP.md`、`docs/api/API_CONVENTIONS.md`、`docs/ai/AI_GUIDELINES.md`、`docs/architecture/OVERVIEW.md`、`docs/database/DATABASE.md`、`docs/modules/ai-intelligence.md`、`docs/modules/tasks.md`、`docs/modules/projects.md`、`docs/modules/external-messages.md`、`docs/modules/INDEX.md`、本报告，以及 Agent Memory `project-m7-ai-context.md` / `MEMORY.md`。

### 2.4 删除

无业务文件删除；未 `pm clear`/卸载设备 App；未删除用户数据；仅删除本次创建的隔离测试数据库。

---

## 3. 测试结果（实际执行命令与结果）

### 3.1 后端

```text
cd backend
.venv/Scripts/python.exe -m pytest -q
=> 全量通过（收集 218 项：原 172 + M7 24+... 明细见下）
.venv/Scripts/python.exe manage.py check
=> System check identified no issues (0 silenced).
.venv/Scripts/python.exe manage.py makemigrations --check --dry-run
=> No changes detected
.venv/Scripts/python.exe manage.py openapi_snapshot --check
=> Schema generation summary: Warnings: 8, Errors: 0
=> OpenAPI snapshot is up to date
```

测试文件收集计数（最终）：

| 文件 | 数量 |
| --- | --- |
| `test_ai_chat.py` | 19 |
| `test_auth.py` | 15 |
| `test_auto_memory.py` | 19 |
| `test_confidence.py` | 10 |
| `test_dreaming.py` | 6 |
| `test_extraction_worker.py` | 6 |
| `test_health.py` | 4 |
| `test_hybrid_retrieval.py` | 5 |
| `test_joint_flow.py` | 1 |
| `test_m7_ai_eval_set.py` | 1（18 场景合成评估） |
| `test_m7_deepseek_provider.py` | 17（JSON/空/截断/限流/配额/超时/非可重试等） |
| `test_m7_intelligence.py` | 26（含端到端、任务证据、近重复合并、任务上下文检索等） |
| `test_m7_retrieval_quality.py` | 1（固定语料基准） |
| `test_memory.py` | 30 |
| `test_memory_extended_api.py` | 7 |
| `test_message_analysis.py` | 7 |
| `test_messages.py` | 9 |
| `test_operations.py` | 5 |
| `test_production_settings.py` | 13 |
| `test_users.py` | 3 |
| `test_vector.py` | 13 |
| **合计** | **218** |

> 注：最终全量回归在修复置信度顺序 bug 后运行（见 §3.4 最终复跑）；测试库为隔离 PostgreSQL，不使用真实用户数据。

### 3.2 Android

```text
cd android
./gradlew testDebugUnitTest assembleDebug --offline -PapiBaseUrl=http://127.0.0.1:8000/api/v1/
=> BUILD SUCCESSFUL
测试 XML：DwsMapperTest 3 + MockDwsGatewayTest 3 + DtoSerializationTest 5 + WorkbenchDtoTest 4 = 15，0 failures
./gradlew --version（官方 Wrapper）
=> 下载 https://services.gradle.org/distributions/gradle-8.14.5-bin.zip 并输出 Gradle 8.14.5 / JVM 21.0.9
```

`connectedAndroidTest` 未建立/未执行；设备验证为 adb 手动交互验证（非 Instrumented 自动化）。

### 3.3 隔离数据库迁移/回滚

在独立数据库执行：

1. 迁移到旧结构（`external_messages 0002`、`tasks 0002`、其余最新），插入旧结构用户/来源/消息/任务数据。
2. 执行 `migrate --noinput` 到最新：旧消息内容保留、`sent_at=None/is_edited=False/is_recalled=False/filter_reason=None`；旧任务 `project_id=None/assignee_type=unassigned/due_precision=unknown`；7 张新表存在；ORM 业务查询与 `schedule_for_message` 正常排队。
3. 回滚：`migrate tasks 0002_...` → `migrate external_messages 0002_messageinsight` → `migrate projects zero`：旧数据仍保留，新增列与新表全部移除。
4. 重新迁移：旧数据保留，新表/字段恢复。
5. 开发数据库只读 `showmigrations`：`projects/tasks/external_messages` 新迁移均未应用；**未执行开发库 migrate**。

### 3.4 最终复跑说明

在增加“近重复洞察合并”与“开放任务上下文”修复后，曾出现一次 `test_m7_ai_eval_set.py` 失败，定位为合并分支在 `confidence` 计算前引用它导致 `INTERNAL_ERROR`；将置信度计算前移后，`test_m7_ai_eval_set.py` 与 `test_m7_intelligence.py` 全部通过，随后执行全量回归，结果通过（218 collected, all passed）。该失败与修复已如实保留在记录中，未降低校验标准或删除测试。

---

## 4. 真实环境验证状态与证据

### 4.1 REAL_DEEPSEEK_VERIFIED ✅

- 环境已配置 `DEEPSEEK_API_KEY`（未打印/未入库）；`AI_PROVIDER=deepseek`；`DEEPSEEK_MODEL=deepseek-chat`。
- 冒烟调用：1 次真实调用成功（`finish_reason=stop`，54 prompt / 12 completion tokens，625ms）。
- 异常测试（MOCK）：空响应、Markdown/非法 JSON（schema 层已有测试）、缺失字段、非法枚举、非法时间、置信度越界、不存在/他用户证据、`finish_reason=length/content_filter`、空 choices、超时、429、402 配额、401/403、5xx、400 非重试、Schema 不匹配；全部通过自动化测试（Provider 17 项 + schema/pipeline 既有测试）。
- 真实评估：固定 16 场景合成数据，仅写入独立隔离数据库（`mindflow_m7_eval_1`，合成用户运行后删除，最终已 drop 数据库）；真实调用 16 次，全部运行成功；详见 §5。
- 迭代评估累计调用 token（实际统计）：首次全量 44,318 + 中间全量 44,121 + 单场景 2,862 + 最终全量 44,387 + 冒烟 66 ≈ **135.8k tokens**（DeepSeek 实际计费以官方账单为准）。

### 4.2 REAL_DINGTALK_VERIFIED ⚠️ PARTIAL / BLOCKED

证据：

- 真机 vivo V2196A / Android 15 上 App 更新安装（`adb install -r`，同签名 `770cbfb5` / SHA-256 `adf4acbd...`）保留数据。
- 设备 DWS 页面显示：`后端=native-process · Native DWS vdev`，真实已授权会话列表（历史同步时间 12-14 19:13），Outbox 待上传 65 条（旧会话缓存）。
- 启动 App 时后台 Outbox 向隔离测试后端 `POST /api/v1/messages/ingest` 成功上报：隔离库查询确认 **50 条来自 1 个会话的真实 DWS 消息**已入库，并自动创建 **1 个 `AnalysisRun(pending)`**。未读取/打印任何消息正文。
- **未执行**：没有对这批真实消息运行 `process_analysis_runs`/DeepSeek 分析，也没有把真实钉钉分析结果展示到 Android；原因是设备未指定可安全测试的单个测试会话，且一次性将 65 条真实私聊上传并发送给第三方模型涉及隐私与“不要一次性读取大量历史聊天”的约束。隔离数据库随后已删除，未持久化保留。
- 结论：真实 DWS 采集/入库/排队链路已观察到真实数据证据；**完整“真实钉钉消息→AI 分析→Android 展示”端到端未验收（BLOCKED）**。如需完整验收，应由用户指定 1 个测试会话/测试账号并明确允许其消息发送给 DeepSeek，然后使用隔离后端执行单会话最小化同步。

### 4.3 DEVICE_TESTED ✅（手工 adb 真机验证）

设备：vivo V2196A（Android 15 / API 35，1080×2400），通过 `adb reverse tcp:8000 tcp:8000` 连接本地隔离后端；测试账号 `devicetest`（仅隔离 DB）；最终 APK 构建 `-PapiBaseUrl=http://127.0.0.1:8000/api/v1/`。

已验证交互（均有后端日志/数据库状态对照）：

| 场景 | 验证结果 |
| --- | --- |
| 登录 | 成功（`POST /auth/login/ 200`）；修正 vivo 输入法拼音组合问题后输入正确用户名/密码 |
| Welcome | 显示后端真实任务候选（如 `整理上线检查表并发给项目组`、候选计数 1、来源标注“后端 AI 分析任务候选（非本地演示数据）”） |
| Assistant | 显示后端候选计数/标题与重要信息数量；快捷入口改为“打开智能工作台”，无 Mock MF-2041 |
| 工作台加载/刷新 | `GET /messages/intelligence/overview 200`、`GET /projects/ 200`；显示时间窗、今日摘要、真实证据消息 ID |
| 任务候选采纳 | 点击采纳 → `POST /task-candidates/1/accept 200` → `GET /tasks/ 200` + `GET /overview 200`；后端生成 `Task(id=1,status=todo,source=ai_extraction)`；最终 APK 不再误弹详情 |
| 候选修改并采纳 | 编辑标题/优先级/负责人 → `POST /task-candidates/3/accept 200`；后端候选 `status=edited,priority=high,assignee_type=current_user`；正式任务同步对应字段 |
| 候选忽略 | `POST /task-candidates/2/ignore 200`；后端候选 `status=ignored`，写入 `AnalysisFeedback(action=ignore)` |
| 候选详情/证据 | 详情弹窗显示标题、描述、AI 判断依据、负责人、时间精度、项目建议置信度、原始证据消息正文/发送人/时间/会话 |
| 任务页 | 只显示后端正式任务（2 条 AI 生成任务），无本地演示任务；显示状态、优先级、负责人、截止、AI 生成标记、证据 ID；任务详情调用 `/tasks/{id}` 与 `/tasks/{id}/evidence` 200，展示关联项目/来源/置信度/创建时间/证据消息 |
| 任务状态流转 | 点击完成 → `POST /tasks/2/complete 200`；后端 `status=done`、`completed_at` 非空；列表刷新一致 |
| 项目页 | 只显示后端项目（Aurora 设备测试项目）；显示名称/描述/状态/创建时间/关键词；点击加载 `GET /messages/intelligence/project-feed?project_id=1 200`，弹窗展示项目洞察/任务候选/关联任务/原始证据 |
| 网络失败与恢复 | 移除 adb reverse 后工作台显示“加载失败：无法连接后端，请确认服务已启动”且不清空已有数据；恢复 reverse 后点击刷新恢复 200 数据（此前观察到失败态截图/dump；恢复验证无错误且数据显示） |
| 证据/摘要/分析状态 | 工作台显示会话摘要与证据消息 ID（如 `#6, #1`）、洞察类型/置信等级（高/中/低可信）与百分比；投影 `AnalysisRun` 最近记录/失败重试按钮已在 API/UI 实现 |
| 最终 APK | 最后一次安装后登录验证 Welcome/Assistant（候选数 0、8 条重要信息/风险、快捷入口“打开智能工作台”）；设备原输入法已恢复 |

设备测试注意事项（已写入技能）：vivo 默认百度输入法会导致 `adb input text` 拼音组合乱码；临时禁用 IME 后输入需避免发送 BACK；安装 APK 后系统可能重新启用输入法；APK 更新后加密 token 可能失效需重新登录；`adb reverse` 可能随 USB 抖动失效；真实 DWS Outbox 在 App 启动时可能自动上传，测试前需明确授权与隔离。

### 4.4 DATABASE_MIGRATION_VERIFIED ✅

见 §3.3。开发库未迁移（等待授权）。

### 4.5 OPENAPI_VERIFIED ✅

- 生成：`python manage.py openapi_snapshot` → `docs/api/openapi.yaml`（约 110KB），`Errors: 0`，`Warnings: 8`（仅 drf-spectacular 枚举组件命名冲突警告，不影响路径/字段/认证/分页/错误响应）。
- 校验：`python manage.py openapi_snapshot --check` 输出 `OpenAPI snapshot is up to date`。
- 覆盖 M7 全部新增路径（analysis-runs/status/contexts/intelligence/overview/project-feed/insights/task-candidates/feedback/projects/tasks evidence）与 JWT `jwtAuth` 安全定义；Android DTO 字段与后端 serializer 对齐（新增 `project_name`、任务证据响应等测试通过）。

### 4.6 GRADLE_WRAPPER_VERIFIED ✅（Windows/JDK21）

- `gradle-wrapper.properties`：`distributionUrl=https\://services.gradle.org/distributions/gradle-8.14.5-bin.zip`，`validateDistributionUrl=true`，无本机绝对路径；AGP 8.13.2 / Kotlin 2.4.21 未改动。
- 执行 `./gradlew --version` 实际从官方 URL 下载并校验成功，输出 Gradle 8.14.5、JVM 21.0.9；随后 `./gradlew testDebugUnitTest assembleDebug --offline` 成功。
- 标准 Linux/macOS 未实际运行（官方 URL 与环境无关；如实标记未跨平台实机验证）。

### 4.7 MOCK_TESTED ✅

- 后端 `FakeLLMClient` 18 场景 + 21/26 项 M7 集成/安全测试 + 17 项 Provider 异常测试全部通过。
- Android JVM 单测 15 项通过（DTO 反序列化/序列化、状态/标签、重复点击保护、DWS mapper/mock）。
- 所有 Mock 测试均未写入真实用户数据。

---

## 5. 质量评估（实际测量，不编造）

### 5.1 真实 DeepSeek 合成 16 场景评估（最终全量运行）

命令：`python manage.py evaluate_m7_analysis --real --output <tmp>`（隔离 PostgreSQL + 合成消息 + 合成用户；结束后删除合成用户，隔离库随后删除）。

| 指标 | 实测结果 |
| --- | --- |
| 场景数 | 16 |
| 真实 DeepSeek 调用次数 | 16（无重试） |
| 运行成功（Schema 通过） | 16 / 16 = **100%** |
| 任务识别（评估器定义） | 10 / 10；Recall **1.0** |
| 任务误报率 | 0.0（无任务场景 0 误报） |
| 任务漏报率 | 0.0 |
| 负责人识别准确率（有预期负责人场景） | **1.0**（10/10） |
| 时间/截止表达准确率（有预期时间场景） | **1.0**（10/10；模糊时间 `有空的时候` 未编造 normalized 时间） |
| 证据引用准确率（模型引用均为真实/当前用户/非撤回消息，且命中预期证据） | **1.0** |
| 洞察类型识别（进展/决策/风险/冲突） | **1.0**（4/4 场景） |
| 重复任务率 | **0.0**（重复任务场景仅 1 个候选、合并 2 条证据） |
| Provider 错误 | 0 |
| 平均模型耗时 | **1631.8 ms** |
| 平均 Token 消耗 | **2774.2 tokens/场景** |
| 总 Token 消耗 | **44,387 tokens** |

逐场景定性观察（真实模型仍存在但已缓解的问题）：

- `ordinary_chat` / `no_task_chitchat`：0 任务、0 洞察。
- `explicit_task`：1 任务（负责人 current_user，相对时间）；`implicit_task`：1 任务（unassigned，低置信度 0.42）。
- `project_progress`：合并后 1 条 progress 洞察；`decision`：1 条 decision；`risk`：1 条 risk + 1 条 progress（不同类型保留）。
- `multi_message_context`：生成 2 个相关任务候选（“周三前提交项目初版”+“补充项目说明文档”），证据 4 条；评估器主任务匹配成功，按“A+D 共同形成一个交付要求”的理想合并仍可继续优化（记录为 P3）。
- `task_update`：修复任务上下文检索后正确输出 `action=update`，关联已有任务 id，截止表达“下周一”；修复前曾漏报（中间一次评估 Recall 0.9），已修复并最终全量重跑通过。
- `task_complete` / `task_cancel`：正确输出 complete/cancel 并关联已有任务；`task_complete` 的候选负责人被模型标为 `other 张三`（完成动作不改变任务负责人，未计入负责人指标，记录为 P3 语义细节）。
- `duplicate_task`：1 个候选、2 条证据、合并正确。
- `unclear_assignee` / `unclear_deadline`：正确 unassigned、模糊时间未编造。

> 以上准确率是**固定 16 条合成场景上的评估器结果**（AI 输出由真实 DeepSeek 生成，服务端校验/关联/去重由真实 M7 管线执行），不代表所有真实私人聊天的准确率。

### 5.2 消息检索评估（固定语料）

`tests/test_m7_retrieval_quality.py`：15 条语料 / 9 个查询（含 1 个无关查询），K=3。

- 增强前基线：Recall@3 **0.7143**，Precision@3 **0.3810**，证据覆盖率 0.7143，无关查询命中 2（如“火星殖民计划”因共享“计划”误召回），平均 1.67 ms。
- 增强后（停用词 + 最低相关性阈值 + 上下文窗口/摘要补全检索查询 + 最近开放任务上下文）：
  - **Recall@3 = 0.75**（8 个相关查询中 6 个命中；同步 6/8）
  - **Precision@3 = 0.6875**
  - **证据覆盖率 = 0.75**
  - **无关查询命中 = 0**
  - **平均检索耗时 = 2.12 ms**
  - 用例明细：关键词精确匹配 1.0；项目名称变化 1.0；时间表达 1.0；任务状态 1.0；跨会话相似内容 1.0；代词+上下文补全 1.0；纯代词无上下文 0.0（依赖上下文窗口补全）；同义词（“付款到账失败报错” vs “支付回调异常”）0.0。
- **是否增加消息级向量检索**：M7.1 **不增加**。依据：核心会话内检索依赖上下文窗口后可达 1.0；跨会话证据检索对明确关键词/项目/任务/时间命中良好；当前未建消息向量 outbox，贸然为全部消息建索引会增加存储、同步、编辑/撤回更新、故障恢复复杂度，且现有 BGE/Qdrant 在开发配置中默认关闭。记录触发条件：当真实语料评估中同义/改写导致的漏召回率 >20% 或重要任务漏检由检索造成时，再复用现有 BGE Embedding + Qdrant 新建消息向量集合/outbox，要求 `user_id` + `conversation_id` 过滤、编辑/撤回同步、幂等与失败恢复，并与关键词做 RRF 融合。

### 5.3 重复任务 / 重复记忆情况

- 重复任务：合成测试与真实评估均 0 重复候选；相同语义（action+title+project+assignee）被去重/合并证据；忽略后语义键抑制。
- 重复记忆：仅生成 `MemoryCandidate(pending, ai_inferred)`，经敏感检测与 `content_hash` 去重；真实评估中 `memory_candidates` 0（测试场景未要求生成记忆；合成评估 18 场景覆盖了记忆候选生成与过滤）。

---

## 6. 遗留问题（按优先级）

### P0（安全 / 数据丢失 / 严重功能错误）

- 无已知 P0。未发现跨用户泄漏、证据越权、硬编码密钥、伪造成功或真实用户数据残留（隔离 DB 已 drop；真实 DWS 自动上报的 50 条仅在已删除隔离库中，未调用 DeepSeek）。

### P1（核心功能不可用）

1. **真实钉钉消息端到端 AI 分析未验收（BLOCKED）**：需用户指定单个测试会话/测试账号并授权向 DeepSeek 发送其消息；当前只验证真实 DWS 采集→隔离后端入库→`AnalysisRun` 排队。
2. **开发数据库未迁移（需授权）**：`projects.0001`、`tasks.0003`、`external_messages.0003` 尚未对开发库执行；在迁移前不能用开发库演示 M7。
3. **Android 无 Instrumented/Compose 交互自动化测试**：真机验证为人工 adb 脚本，存在回归成本；需补充 Compose UI/Robolectric 或设备测试。

### P2（重要体验问题）

1. vivo 上 APK 覆盖更新后加密会话 token 失效，用户需重新登录（未清 App 数据；DWS 数据保留）；需确认是否 Keystore/安装策略导致并改善恢复体验。
2. DWS Outbox 在 App 启动时自动上传且没有按会话询问/上限提示；对于真实私聊场景存在无意上传大量历史消息的风险，建议增加“仅用户确认后上传/单会话范围显示/暂停自动上传”控制。
3. 保留的演示页面（待你决定/执行跟踪/结果审核/消息）仍使用本地 Mock 任务/事件，已通过标题与抽屉标注“（演示）/本地演示”并在消息页加提示，但长期应移除或放入明确 Demo 模式。
4. 真实模型在 `multi_message_context` 下仍输出 2 个相邻任务而非合并为一个交付任务；可由 Prompt 进一步强调或按项目/截止聚合候选。

### P3（优化项）

1. `task_complete` 候选负责人被模型标为 `other`（不影响完成状态流转），可在服务端对 complete/cancel 候选规范化 assignee 或忽略。
2. OpenAPI 仍有 8 个 enum 命名冲突 warning，可配置 `ENUM_NAME_OVERRIDES` 消除。
3. 消息检索同义词/改写仍为零召回；按 §5.2 触发条件评估消息向量索引。
4. `evaluate_m7_analysis` 评估器为关键词启发式匹配，可升级为更严格的期望集合比较；当前真实评估中 `multi_message_context` 的额外相关任务未计为误报。
5. 设备启动时 App 自动恢复 session 与后台 DWS 上传 token 刷新存在潜在竞争，需进一步日志定位（本次观察到更新安装后 401 现象）。

---

## 7. 后续建议（M8 前置条件）

1. **先完成 M7.1 阻塞项**：
   - 用户明确指定测试钉钉会话/测试账号并授权最小化消息同步 + DeepSeek 分析，完成真实钉钉端到端验收；
   - 授权后在备份/隔离验证基础上执行开发库迁移；
   - 增加 Android Compose/instrumented 或 Robolectric 测试覆盖工作台、任务页、项目页交互与状态。
2. **M8 建议方向**（仅在 M7.1 验收关闭后启动）：
   - 任务/项目提醒与日历集成（明确用户时区、免打扰、权限）；
   - 多来源采集（M4 系统分享 + 飞书适配器骨架，保持 DWS 为核心）；
   - 真实消息级语义检索（按 §5.2 评估触发后实施，复用 BGE/Qdrant）；
   - 项目进展时间线与决策/风险版本化（基于现有 AIInsight + EvidenceReference）；
   - AI 用量/成本仪表盘与配额控制（利用 `AnalysisRun` token 字段）；
   - 清理剩余本地演示页面，统一到后端真实数据或独立 Demo 模式。

---

## 最终状态标记汇总

| 项 | 状态 |
| --- | --- |
| M7.1 代码实现（后端 + Android 数据统一 + Provider + OpenAPI + Wrapper） | IMPLEMENTED |
| 后端自动化测试（218 项） | UNIT_TESTED / INTEGRATION_TESTED（隔离 PostgreSQL） |
| M7 18 场景合成评估 | MOCK_TESTED |
| 真实 DeepSeek 16 场景合成评估 + Provider 冒烟 | REAL_DEEPSEEK_VERIFIED |
| 真实钉钉消息端到端（AI 分析 + Android 展示） | BLOCKED（仅验证真实 DWS 会话/Outbox→隔离后端入库 50 条+排队；真实内容未送 DeepSeek） |
| Android 编译/单测（15） | UNIT_TESTED |
| Android 真机工作台/任务页/项目页/候选操作/网络异常 | DEVICE_TESTED（手工 adb；非 Instrumented） |
| 隔离数据库旧→新→回滚→重迁 | DATABASE_MIGRATION_VERIFIED |
| OpenAPI 快照生成与一致性校验 | OPENAPI_VERIFIED（0 errors / 8 warnings） |
| Gradle Wrapper 官方分发构建 | GRADLE_WRAPPER_VERIFIED（Windows/JDK21；Linux/macOS 未实机） |
| 开发数据库迁移 | BLOCKED（未授权，未执行） |
| 项目技能文件 | `.claude/skills/mindflow-device-verification/SKILL.md`、`.claude/skills/mindflow-regression-check/SKILL.md` |

**最终结论：CONDITIONAL PASS**。核心代码、回归、真实 DeepSeek 评估、真机 UI、迁移隔离验证、OpenAPI 与 Wrapper 均完成；真实钉钉端到端 AI 验收与开发库迁移因外部授权/隐私范围限制保持 BLOCKED，已在报告中明确列出。
