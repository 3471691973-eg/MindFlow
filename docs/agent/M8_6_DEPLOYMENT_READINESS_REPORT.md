# M8.6 部署与发布准备报告

> 日期：2026-12-15
> 结论：**部署配置检查与资源方案 PASS（文档/模板/本地评估）；实际生产服务器硬件与生产部署 BLOCKED（无服务器访问/凭据，未执行部署、未改动生产配置）；开发库迁移仍需批准且本地缺 pg_dump 前置**

## 1. 服务器与部署环境重新核实

- 历史报告记录生产环境为 4C / 4GB RAM / 40GB SSD / 3Mbps 带宽；**本轮无目标服务器访问权限/连接配置，无法重新核实当前实际配置，不得假定仍一致**。本报告中的生产资源数值均为基于 4C/4GB 基线的估算与推荐，不是实测结果。
- 本轮未对生产/目标服务器执行任何命令、未部署、未修改生产配置、未生成或签名 APK。
- 本地开发机（Windows 11）仅用于自动化/隔离评测与构建；可复现评测命令与结果见 `M8_6_AGENT_EVALUATION_REPORT.md`（Fake 42 场景均耗时 169.9ms；真实 DeepSeek 5 场景 P50 2,593ms / P95 5,483ms / 14,218 tokens）。本地未对 BGE ONNX/Qdrant/PostgreSQL/Worker 进行服务器级内存压测，不伪造实测数据。

## 2. 组件资源评估（4C/4GB 基线推荐，需目标机实测）

| 组件 | 建议/估算常驻内存 | 配置建议 |
| --- | --- | --- |
| Django API（Gunicorn 2 workers） | 250–450 MB | `--workers 2 --timeout 90 --max-requests 1000`；示例 unit `docs/deployment/systemd/mindflow-api.service`；反向代理 HTTPS |
| PostgreSQL 16 | 512 MB–1 GB | shared_buffers 256MB；每日 `pg_dump -Fc` 保留 7 天（需安装客户端工具）；连接数限制 |
| Redis（prod settings 强制 CACHE_URL） | 50–150 MB | maxmemory 128–256MB；仅缓存/限流用途 |
| Analysis Worker（`process_analysis_runs --loop`） | 150–300 MB | 单进程；`--sleep 10 --limit 20` |
| **Agent Worker（`run_agent_worker --loop --sleep 2`）** | **150–300 MB** | **推荐 1 个常驻实例**（夜间/低峰可 2 实例；依赖 DB Queue lease/fencing）；设备/OS 级沙箱见 systemd 模板 |
| Memory workers（extraction/operations/dreaming） | 每个 100–200 MB | systemd timer 错峰/`--once`，避免常驻多进程 |
| Qdrant | 200–500 MB（仅 `MEMORY_VECTOR_ENABLED=true`） | 默认关闭；4GB 机器建议保持关闭 |
| BGE ONNX embedding | 300–600 MB（仅启用向量） | 默认关闭；如启用需独立机器/降配 API worker 并实测内存峰值 |
| 系统/日志/磁盘余量 | ≥500 MB | 保留 15–20% 空闲内存与磁盘 |

**结论**：默认配置（向量/Qdrant/BGE 关闭，Redis + PG + 2 Gunicorn + 1 Analysis Worker + 1 Agent Worker + Memory timer）预计常驻约 **1.4–2.5 GB**，4C/4GB **理论可行但未在目标机实测**；若同时启用 Qdrant+BGE+多常驻 Worker 预计 2.5–3.5GB+，内存竞争/OOM 风险高，需拆分或关闭。高并发 API（同步 AI 聊天/大上下文）需压测；Agent 工具与模型调用在 Worker 中异步执行，不阻塞 HTTP 请求。

### 推荐运行限制（默认策略与预算）

- Agent Worker 数量：生产默认 1 个常驻（可水平扩到 2，靠 DB 租约/fencing 防重）；`AGENT_JOB_LEASE_SECONDS=120`；Worker systemd `MemoryMax=512M`、`CPUQuota=100%`、`TasksMax=64`。
- 每用户并发 Run：`AgentProfile.max_concurrent_runs=2`（小规模可默认 1–2；后台单 Worker 实际串行推进）；建议通过 Policy `max_tool_calls=10–15`、`max_model_calls=6–8`、`max_total_tokens=15000–20000`、`max_execution_seconds=300–600`、`max_retries=2`、`max_replans=2`。
- 单 Run 限制：`AGENT_PLAN_MAX_STEPS=12`；`max_tokens` 默认 20,000（可请求收紧）；单次工具超时默认 30s（test 配置 60s）；`AGENT_MAX_FILE_BYTES=200000`；`AGENT_MAX_TOOL_OUTPUT_BYTES=65536`；`AGENT_COMMAND_TIMEOUT_SECONDS=60`。
- 日志/磁盘：应用日志仅 console（含 request_id、run/tool id/状态/耗时，不含正文/密钥）；建议 systemd/journald 或 logrotate，应用日志保留 30 天；Agent `agent_tool_executions.output_redacted` 单条受 64KB 输出限制但长期累积需定期归档/清理策略（建议保留 90–180 天后清理旧已完成运行/执行明细或分区）；每日 `pg_dump` 保留 7 天并定期恢复演练。
- 告警：`/api/v1/health/`、`/api/v1/messages/intelligence/observability`、Agent `/api/v1/agent/overview`（活跃/等待审批/失败/预算）、`AgentJob` 积压/租约失败数、磁盘/内存、DeepSeek 错误率/429/402、Kill Switch/撤销事件告警（可 cron + 日志/systemd 集成，当前无内置告警平台）。

## 3. 发布配置检查

| 项目 | 状态/要求 |
| --- | --- |
| Android Release API Base URL | 当前占位 `https://api.mindflow.invalid/api/v1/`（不可解析）；发布必须 `-PapiBaseUrl=https://<real-domain>/api/v1/` 重建 |
| HTTPS/网络安全 | Release `network_security_config` 严格禁明文（已核对 Release APK）；debug 仅本地例外；Android API 必须 HTTPS |
| Release 签名 | **未配置正式签名密钥，APK 未签名**（`app-release-unsigned.apk`）；密钥由用户管理，禁止写入仓库/聊天/APK；需正式签名后在真机验证 R8 包 |
| DeepSeek Key | 仅服务端环境变量（当前开发 `.env` 存在，报告/日志不输出）；Android 不持有；发布需独立生产 Key 注入 |
| PostgreSQL 凭据 | 环境 `DATABASE_URL`；prod 校验要求显式 PostgreSQL 且非开发默认；不得写入代码/日志 |
| DWS 凭据 | 仅 Android App 私有目录（DWS 官方授权）；不上传后端、不复制 Windows DPAPI；keychain 未 Keystore 包裹（P2） |
| 环境变量新增 | `AGENT_ENABLED`、`AGENT_WORKSPACE_ROOT`、`AGENT_MAX_CONTEXT_CHARS`、`AGENT_PLAN_MAX_STEPS`、`AGENT_PLAN_MAX_REPAIR_ATTEMPTS`、`AGENT_APPROVAL_TTL_SECONDS`、`AGENT_MAX_TOOL_OUTPUT_BYTES`、`AGENT_MAX_FILE_BYTES`、`AGENT_COMMAND_TIMEOUT_SECONDS`、`AGENT_JOB_LEASE_SECONDS`、`AGENT_TOOL_CPU_SECONDS`、`AGENT_TOOL_MEMORY_MB`、`AGENT_TOOL_FSIZE_MB`、`AGENT_TEST_COMMANDS`（运维固定配置）、`AI_INPUT_PRICE_PER_1M_USD`/`AI_OUTPUT_PRICE_PER_1M_USD`（费用估算可选） |
| DEBUG | 生产必须 `config.settings.prod`（`DEBUG=False`）+ `DJANGO_SECRET_KEY`（≥50 非占位）、`DJANGO_ALLOWED_HOSTS`（非 `*`）、`CACHE_URL=redis://` 等由 fail-fast 校验；开发 `.env` 不可用于生产 |
| CORS/CSRF | 原生 Android 不需要 CORS；当前未引入 django-cors ORIGINS；Django Admin 跨域需另配；prod 强制 HTTPS cookie/SSL redirect/HSTS；`CSRF_TRUSTED_ORIGINS` 从环境配置 |
| 日志脱敏 | 后端日志/事件/工具输出脱敏（密钥 pattern + 敏感键）；检查无请求正文/Token 输出；生产日志集中收集时禁止开启敏感调试 |
| 错误监控 | 当前无 Sentry/APM；建议接入或至少日志/健康检查告警（未配置） |
| 数据库备份 | 本地便携 PostgreSQL 缺 `pg_dump`，生产必须安装匹配版本客户端并验证备份恢复；当前无自动备份 cron（需运维配置） |
| Worker 守护 | 提供 `docs/deployment/systemd/mindflow-agent-worker.service` 与 API 示例 unit（低权限用户、systemd sandbox、重启策略、MemoryMax/CPUQuota）；**未在 Linux 目标机执行验证** |
| 服务重启策略 | systemd `Restart=on-failure RestartSec=5`；Worker 幂等/租约恢复支持重启；Gunicorn 优雅重启 |
| 迁移 | 开发库 10 项 pending 未迁移；目标库需先备份/克隆演练/维护窗口执行；详见 `M8_6_DATABASE_MIGRATION_READINESS.md` |

## 4. 生产环境风险/阻塞

1. **BLOCKED**：目标服务器当前配置/访问未提供，无法实测资源/部署；未部署、未修改生产配置。
2. **BLOCKED**：开发库迁移未批准；本地缺原生 PostgreSQL 备份工具，批准前需补齐并验证备份。
3. **BLOCKED**：Android Release 未签名、API 占位域名、真机安装/验证未批准。
4. **风险**：4GB 内存下启用向量/BGE 与多 Worker 有 OOM/swap 风险；建议默认关闭向量或拆分服务；Agent Worker 内存/CPU 隔离需依赖 systemd/容器，当前仅提供模板未实测；无错误监控/自动备份/告警平台；DWS keychain P2；白名单测试命令如被允许执行非幂等副作用需运维审查脚本；工具隔离非 OS 完整沙箱（见安全报告）。
5. 生产上线前必须完成：服务器实测/压测、安装 pg_dump/备份恢复演练、Redis/HTTPS/密钥配置、systemd sandbox 验证、正式签名与真实域名 Release 构建、真机验证、真实钉钉授权后的最小化 E2E、开发库迁移批准。
