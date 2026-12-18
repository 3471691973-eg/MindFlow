# M8.6 基线复核与风险盘点

> 日期：2026-12-15
> 方式：只读检查当前仓库源码、配置、测试、迁移、OpenAPI 与本地环境；未执行开发库迁移、未授权真实钉钉会话、未安装/操作 Android 设备、未 commit/push/tag。

## 1. 当前实际状态（与历史报告核对）

| 项目 | 实际检查结果 | 与 M8.5 报告差异 |
| --- | --- | --- |
| Git | 分支 `main`，HEAD `7deba2b`，工作区 100 项未提交变更（M7/M8 全部保留） | 一致（仅未提交变更数增加） |
| 后端代码 | `backend/apps/agent/` 存在 models/serializers/schema/redaction/events/policies/approvals/budget/context/planner/tools/runtime/api/management commands；`tools/` 5 文件，`runtime/` 4 文件，`management/commands/` 3 命令 | 一致 |
| 后端测试 | 已实现 46 项 agent 测试（foundation 7、planner 10、tools 5、runtime 9、security 8、worker 4、eval 2、smoke 1）+ 243 既有 = 289 | 一致（本阶段前复跑 289 passed） |
| Android | AgentRepository/AgentCenterScreen/Agent DTOs/AgentApi/ViewModel/导航已接入；69 项测试（8 Agent Repository + 15 Agent Compose UI + 46 既有） | 一致 |
| 构建 | Debug/Release `assemble` 成功；Release 未签名、API 占位 `https://api.mindflow.invalid/api/v1/`、R8 开启 | 一致 |
| OpenAPI | 当前生成 0 errors / 10 warnings；`openapi_snapshot --check` up-to-date | 一致 |
| 开发数据库 | PostgreSQL 16.16；`mindflow` 库已应用 **37**（auth 12/token_blacklist 12/admin 3/memory 3/contenttypes 2/users 2/ai 2/sessions 1）；待迁移 **9**（`agent.0001_initial` + M7.3 的 `external_messages.0001–0004`、`projects.0001`、`tasks.0001–0003`）；无迁移分叉 | 一致；**未执行迁移** |
| 隔离评测环境 | 上一阶段 `mindflow_m8_eval` 已清理；本阶段需新建隔离库演练 | 一致 |
| 备份工具 | 本地便携 PostgreSQL bin 中**未找到 `pg_dump/pg_restore/psql`**；仅在 `PATH` 检查也无结果 | 新增环境风险：开发/演练环境缺少原生 PostgreSQL 备份工具，需在部署/迁移前安装客户端或在报告中给出替代验证与前置条件 |
| 真实钉钉 E2E | 仍未获用户指定测试会话/范围/上传/真实消息发送 DeepSeek 授权 | 一致（BLOCKED） |
| Android 真机 | 本轮不执行安装（按 M8.6 约束需用户明确批准；历史设备拒绝 `INSTALL_FAILED_ABORTED`） | 一致（BLOCKED） |

## 2. 已验证能力（基于现有源码与测试）

- AgentRun/Plan/Step/ToolExecution/Approval/AgentJob/AgentTrigger 数据模型与 API；Plan 版本不可覆盖；Event 有序脱敏；默认拒绝 Policy/Grant；审批批准/拒绝/过期/参数篡改/策略版本变化；Runtime 观察/重试/重规划/暂停恢复/取消/预算/deadline/Worker 租约恢复/子进程取消；25 工具与路径安全；Context Builder 消息授权过滤；Memory 检索与完成经验；Android Agent Center 7 标签与 Repository 状态/错误/忙碌保护。

## 3. 本阶段只读审查发现的风险（需修复或明确记录）

1. **审批绑定缺少 Plan 版本与 Grant 版本**（高风险，需修复）：`ApprovalRequest` 仅含 `policy_version`、`input_hash` 等，未记录 `plan_version`、`grant` / `grant_version`；`ToolGrant` 无版本字段。任务书要求审批绑定 Plan 版本与 Grant 版本，授权更新/计划变化后旧审批不得生效。→ 新增字段 + 迁移 `agent.0002` + 校验逻辑 + 测试。
2. **Worker 长任务租约风险**：Worker 只在任务开始/结束时心跳；若工具或模型调用超过 lease，另一 Worker 可能重新领取并并发执行同一 Run；缺少旧 Worker 失效后的 fencing（旧 Worker 仍可能写回结果）。→ Worker 心跳线程 + advance_run 每次动作前检查当前 job 所有权 + 写回前校验 + 测试。
3. **子进程树终止与执行环境污染**：`run_process` 仅 `proc.terminate()` 直接子进程，可能留下孙进程；HOME/TEMP 仍继承系统环境；缺少 POSIX 资源限制。→ POSIX 新会话/进程组终止、Windows `taskkill /T /F`（固定 argv 非 shell）兜底；每次执行独立临时 HOME/TMP；POSIX `resource` 软/硬限制；测试验证取消/环境隔离。
4. **`project.list_documents` 路径安全弱于 `_list_files`**：直接 `rglob` 未逐项校验符号链接/敏感路径。→ 复用安全列表逻辑。
5. **工具/结果回读与崩溃窗口**：Worker 在工具真实副作用后、DB 写回前崩溃时，`ToolExecution` 仍 RUNNING；恢复逻辑会标记 WORKER_LOST 并复用幂等键重试。需逐工具说明幂等/回读/重复风险并补充崩溃窗口测试（document.create/task.create 验证不重复副作用）。
6. **评测场景数不足**：当前 Fake 8 / 真实 DeepSeek 4，且指标缺少 Plan Schema 合法率、P50/P95、prompt/completion token 拆分、费用估算、未授权消息上下文计数、更多安全/恢复场景。→ 扩展至 ≥35 个固定场景（Fake 全量 + 真实 DeepSeek 小规模合成子集），完善指标与失败记录。
7. **部署隔离与备份前置条件**：当前 Worker 为同机最小权限子进程而非 OS 沙箱；Windows 开发无法验证 systemd/AppArmor/cgroup；便携 PostgreSQL 缺少 `pg_dump`。→ 提供 Linux systemd sandbox 配置模板与生产前置条件，Windows 明确未验证；备份演练使用可用的 Python 逻辑导出/恢复或明确阻塞条件。
8. **Android 旋转状态保持**：AgentCenterContent 使用 `remember` 而非 `rememberSaveable`，旋转/重建可能丢失标签与表单输入。→ 关键简单状态改为 `rememberSaveable` 并增加状态恢复测试。
9. **历史报告与代码一致**：未发现 M8 代码缺失或 Mock 冒充真实；真实钉钉/真机/开发库迁移仍为外部阻塞，未发现新的 P0。

## 4. 本阶段需要修改的模块

- `backend/apps/agent/models.py`、新迁移 `0002_*`、`serializers.py`、`approvals.py`、`policies.py`、`runtime/runtime.py`、`runtime/jobs.py`、`management/commands/run_agent_worker.py`、`tools/workspace.py`、`tools/builtins.py`、`budget.py`、`planner.py`、`management/commands/evaluate_agent.py`。
- 新增/扩展测试：`tests/agent/test_agent_security.py`、`test_agent_worker.py`、`test_agent_tools.py`、`test_agent_eval.py`、新增 `test_agent_dingtalk_chain.py`、评测场景 JSON 与结果 JSON。
- Android：`AgentCenterScreen.kt`（rememberSaveable）、`AgentCenterUiTest.kt`（状态恢复）、`AgentRepositoryTest.kt`（可选 401/错误路径）。
- 配置/文档：`config/settings/base.py`（工具资源限制、价格估算配置）、`docs/agent/M8_6_*`、更新 M8 既有文档/Known Issues/安全模型/用户指南/API/数据库/README/CLAUDE/AGENTS/Agent Memory。
- 部署模板：新增 systemd sandbox 示例到 `docs/deployment/systemd/`。

## 5. 不应修改的模块

- 不重建 M7 消息/任务/记忆/会话授权模型；不改 `collection_enabled/upload_enabled/ai_analysis_enabled` 语义；不改 M8 核心架构/状态机整体设计（只做增强字段与安全加固）；不引入 Docker/新 Agent 框架；不引入任意 Shell/Python 工具；不修改 Android 既有 M7 页面行为；不删除既有测试/断言；不自动操作开发库、真实钉钉、设备、Git。
