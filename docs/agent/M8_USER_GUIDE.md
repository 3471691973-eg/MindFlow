# M8 Agent 使用指南（实际可操作步骤）

> 日期：2026-12-15
> 重要：当前开发数据库**未执行迁移**（含 M7.3 的 8 项 + M8 `agent.0001`）。请只在隔离数据库验证/使用；不要擅自迁移开发库或生产库。真实钉钉会话不会自动授权，真实聊天不会自动发送给 DeepSeek。

## 1. 启动后端（隔离数据库）

先在 PostgreSQL 创建隔离库（示例名 `mindflow_m8_dev`），仅在隔离库迁移：

```bash
cd backend
# 设置隔离数据库（示例，不修改 .env；凭据请用本机实际值）
export DATABASE_URL=postgres://mindflow:mindflow@127.0.0.1:5432/mindflow_m8_dev
python manage.py migrate --noinput
python manage.py check
python manage.py runserver 0.0.0.0:8000
```

- 生产配置需 `config.settings.prod` + 环境变量（见 `docs/deployment/M7_3_BACKEND_DEPLOYMENT_READINESS_REPORT.md`）；M8 未部署。
- 健康检查：`GET http://127.0.0.1:8000/api/v1/health/`。

## 2. 启动 Agent Worker（HTTP 请求外执行）

```bash
cd backend
export DATABASE_URL=... # 同上隔离库
python manage.py run_agent_worker --loop --sleep 2
# 或只处理一批任务：python manage.py run_agent_worker --once --limit 10
# 周期检查主动触发器（需在 Policy 开启 proactive_enabled 并创建 enabled Trigger）：
python manage.py run_agent_triggers --once
```

Worker 使用 DB 队列租约/心跳，可安全重启；租约过期任务会被自动回收重试。默认 Worker 使用真实 DeepSeek Provider（需要服务端 `DEEPSEEK_API_KEY`，不会返回假成功；未配置会在 Run 上记录失败）。

## 3. 启动 Android

```bash
cd android
# 模拟器：
./gradlew assembleDebug
# 真机 USB（后端 8000 通过 adb reverse）：
adb reverse tcp:8000 tcp:8000
./gradlew assembleDebug -PapiBaseUrl=http://127.0.0.1:8000/api/v1/
adb install -r app/build/outputs/apk/debug/app-debug.apk
```

- 登录后打开抽屉 → **Agent Center**。
- 本阶段 Android 仅执行了 JVM 单测/Compose UI 自动化与构建（69 tests 全部通过）；真机安装升级需用户自行在设备确认（M7.3 遇到设备拒绝安装；本轮未获真机授权，不自动安装/卸载/清数据）。
- Release 构建默认未签名、API 为占位地址，仅用于配置审查；正式发布需用户签名密钥与真实 HTTPS 域名（见 M7.3 RC 报告）。

## 4. 开启 Agent 与配置策略

- Android Agent Center → **设置** 标签：开启/停用 Agent，选择模式（Assist / Supervised / Autonomous）、风险策略（approve_all/auto_low/approve_high/deny_high）、最大风险等级、工具/模型/Token/执行时间预算、允许工作区、主动执行开关、最大并发运行；保存后策略版本 +1（旧审批自动失效）。
- 或 API：
```bash
curl -X PATCH /api/v1/agent/policy -H "Authorization: Bearer <access>" -H "Content-Type: application/json" \
  -d '{"autonomy_mode":"supervised","allowed_workspaces":["demo"]}'
```
- 工作区目录需预先存在于服务端 `AGENT_WORKSPACE_ROOT`（默认 `backend/agent_workspaces/`，可在环境变量配置）下，例如 `agent_workspaces/demo/`。不要将 `.env`/密钥放入工作区（工具会拒绝读取/写入敏感路径）。

## 5. 授予工具权限（默认拒绝，必须显式授权）

- Android → **工具** 标签：填写“授权项目 ID”（逗号分隔，如 `3`）与“授权工作区”（如 `demo`），选最大风险与审批模式，对具体工具点击“授权此工具”；已有授权可禁用/启用/更新范围/撤销。
- 或用 API：`POST /api/v1/agent/tool-grants`，示例：
```json
{"tool_name":"document.create","allowed_projects":[3],"allowed_workspaces":["demo"],"max_risk_level":"L1","approval_mode":"inherit"}
```
- L2 工具（如 `task.create`、`document.update`）需 `max_risk_level` 至少 `L2` 且默认在 Supervised 模式下需要审批。
- 撤销授权会立即阻止后续调用，并取消该工具待处理审批；已等待的运行会被结束。

## 6. 创建目标与查看计划

- Android → **新目标**：输入目标（如“查看当前项目概览并在工作区 demo 创建 docs/progress.md 后读回验证”），选择模式/预算/关联项目 ID，点击“创建并开始”。
- 返回运行 ID 后可在 **首页/运行** 查看状态；**计划** 标签展示目标摘要、版本切换、步骤（工具、风险、依赖、状态、参数摘要/错误）。
- Assist 模式只生成计划并进入 `ready`，不执行工具。

## 7. 审批操作

- 需要审批时 Run 进入 `waiting_approval`，步骤 waiting_approval，**审批** 标签显示操作摘要、工具、风险、原因、参数摘要、策略版本与过期时间。
- 点击“批准执行”后后端重新校验权限/参数/策略并入队 Worker 继续执行；点击“拒绝”结束运行且不执行。
- 参数改变或策略版本变化后旧审批失效，会生成新的待审批请求；不要把审批当作绕过授权的工具。

## 8. 查看运行结果、停止与 Kill Switch

- **运行** 标签查看状态、预算使用、错误/结果、步骤状态与事件时间线；按钮：刷新详情、暂停（运行中/排队）、恢复（暂停后）、重新规划、取消运行（可填原因）。
- 取消会终止正在运行的白名单测试子进程（真实进程取消），保存状态与审计记录。
- **设置** → Kill Switch：开启后立即取消所有活跃运行、取消待审批/队列任务并拒绝新运行/批准/工具调用；关闭后恢复可用。Kill Switch 不会删除历史记录。

## 9. 隔离评测与测试命令

```bash
# 后端全量测试（使用隔离 PostgreSQL 测试库）
cd backend
python -m pytest -q
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py openapi_snapshot --check

# Agent 固定评测（必须 --confirm-isolated，且数据库名需包含 test/eval/m8）
export DATABASE_URL=.../mindflow_m8_eval
python manage.py evaluate_agent --provider fake --confirm-isolated
python manage.py evaluate_agent --provider deepseek --confirm-isolated --output tests/agent/evals/real_eval_result.json

# Android
cd android
./gradlew testDebugUnitTest --offline
./gradlew assembleDebug --offline
```

## 10. 撤销与清理

- 撤销单个工具授权：Android 工具页“撤销授权”或 `POST /api/v1/agent/tool-grants/{id}/revoke`。
- 停用整个 Agent：设置关闭 `enabled` 或开启 Kill Switch。
- 停止 Worker：Ctrl+C / 终止 `run_agent_worker` 进程（正在处理的 Job 租约过期后会被回收）。
- M8 没有自动解除/授权真实钉钉会话的能力；消息授权继续通过 DWS 会话管理页独立管理。


---

## M8.6 补充操作与注意事项

- 开发库仍存在 10 项 pending migrations（含 `agent.0002`）；请勿在开发库直接 migrate；隔离演练步骤见 `docs/agent/M8_6_DATABASE_MIGRATION_READINESS.md`。
- 生产部署 Agent Worker 请参考 `docs/deployment/systemd/mindflow-agent-worker.service`（独立低权限用户 + systemd sandbox + MemoryMax/CPUQuota），并预先创建/限制 `AGENT_WORKSPACE_ROOT` 权限；Windows 开发环境不具备 Linux systemd 隔离，不能视为生产沙箱验证。
- 评测命令扩展为 42 个 Fake 场景与 5 个真实 DeepSeek 合成场景；运行命令与报告见 `docs/agent/M8_6_AGENT_EVALUATION_REPORT.md`。如配置 `AI_INPUT_PRICE_PER_1M_USD`/`AI_OUTPUT_PRICE_PER_1M_USD`，评测输出会增加估算费用。
- 审批现在绑定 Plan 版本与 Grant 版本；更新 Grant 范围/策略或重新规划后需重新审批。
- Android Debug/Release 构建与自动化测试（71 项）已通过；真机安装需用户明确批准（见 `M8_6_ANDROID_READINESS_REPORT.md`）；Release 仍未签名且 API 域名为占位。
