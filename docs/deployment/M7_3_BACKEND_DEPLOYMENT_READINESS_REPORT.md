# M7.3 数据库迁移与后端部署就绪报告（G5）

> 日期：2026-12-15
> 结论：**开发库迁移只读审查完成，未执行 migrate（需用户批准）；隔离库已通过历史迁移回滚验证；4 核 4GB 部署在默认关闭向量/BGE 条件下理论可行但未在目标服务器实测。未修改任何生产配置或执行部署。**

## 1. 开发数据库只读检查（已验证）

执行命令（只读）：

```bash
cd backend
.venv/Scripts/python.exe manage.py migration_preflight
```

实际输出摘要：

| 项 | 结果 |
| --- | --- |
| 引擎 | `django.db.backends.postgresql` |
| 数据库 | 名称 `mindflow`，`127.0.0.1:5432`（报告不含凭据） |
| 环境标识 | 开发环境（`.env`：`DJANGO_ENV=development`，`DEBUG=True`，`ALLOWED_HOSTS=['*']`；**不可直接用于生产**） |
| 已应用 migrations | 37 |
| 待应用 migrations | 8（见 §2） |
| 迁移依赖关系 | Django 迁移图解析成功；无 leaf conflicts（无分支/冲突） |
| 备份要求 | `backup_required_before_migrate=true` |
| 是否执行迁移 | **否**（本轮严格只读，未对开发库执行 migrate，未连接生产库） |

## 2. 8 项 pending migrations 逐项审查

所有 8 项均为**新增表、新增列、索引/约束或 choices 元数据调整**；未发现 `RemoveField` / `DeleteModel` / `RunPython` / `RunSQL` / 字段类型破坏性转换；无历史数据改写脚本。

| Migration | 依赖 | 操作内容 | 风险与说明 |
| --- | --- | --- | --- |
| `external_messages.0001_initial` | users | 新建 `MessageSource`、`ExternalMessage`、`MessageSyncRecord` 表、索引与约束 | 新空表创建，无历史数据；锁风险低 |
| `external_messages.0002_messageinsight` | users | 新建 `MessageInsight` 表 | 新空表创建，无历史数据 |
| `external_messages.0003_aiinsight_analysisfeedback_analysisrun_and_more` | external_messages 0002/users | 新建 6 张 M7 表（AIInsight/AnalysisFeedback/AnalysisRun/ConversationContext/EvidenceReference/TaskCandidate）；`ExternalMessage` 新增 6 列（`sent_at`/`edited_at`/`filter_reason`/`recalled_at` 可空；`is_edited`/`is_recalled` bool 默认 false）；共 29 AddField、18 AddIndex、24 AddConstraint | 现有 `ExternalMessage` 表加可空/带默认值列（PG 11+ 默认值元数据存储，通常快速）；索引在新表上；若历史消息量很大，执行前应检查表行数并在维护窗口执行 |
| `external_messages.0004_conversationauthorization_and_more` | external_messages 0003/users | 新建 `ConversationAuthorization`（默认 unauthorized，三层开关默认 false）、`ConversationAuthorizationEvent` 及索引/唯一约束 | 新空表；不改变历史消息数据；回滚会删除授权配置与审计事件（见 §4） |
| `projects.0001_initial` | users | 新建 `Project` 表（含 PostgreSQL `ArrayField` keywords） | 新空表，无历史数据 |
| `tasks.0001_initial` | users | 新建任务表 | 新空表（若旧 dev 库无 tasks 表） |
| `tasks.0002_task_ai_generated_task_client_request_id_and_more` | external_messages 0002 / tasks 0001 / users | 已有 Task 表新增 4 列：`ai_generated` bool 默认 false、`client_request_id` 可空 UUID、`completed_at` 可空、`source` 默认 `manual`；`status` choices 增加 `doing`（仅元数据）；新增索引 `idx_tasks_user_updated`；条件唯一约束 `uq_tasks_user_client_request`（`client_request_id IS NOT NULL` 时 `(user, client_request_id)` 唯一） | 有历史数据时默认值回填为元数据；需对既有行检查唯一约束冲突（已有 `client_request_id` 全部为新增列 NULL，不冲突）；索引/约束创建会短暂锁表，建议维护窗口执行 |
| `tasks.0003_task_assignee_name_task_assignee_type_and_more` | external_messages 0003 / projects 0001 / tasks 0002 / users | Task 表新增 5 列：`assignee_name` 可空、`assignee_type` 默认 `unassigned`、`due_expression` 默认 `''`、`due_precision` 默认 `unknown`、`project` 可空外键（`SET_NULL` 指向 `projects.project`）；新增索引 `idx_tasks_user_project` | 依赖 projects.0001 建表在前；加可空/默认值列与外键检查（现有行 project 为 NULL），锁风险低–中（视 tasks 行数） |

**不可逆操作检查**：前向迁移无字段删除/表删除/数据转换；逆向回滚（`migrate <app> <prev>`）会删除新增列或新表（尤其 0004 授权与审计表），对真实数据不可随意回滚，应采用迁移前备份恢复策略。

## 3. 数据安全与迁移执行方案（待用户批准，未执行）

1. **备份**：维护窗口前执行 `pg_dump -Fc -h 127.0.0.1 -p 5432 -U <user> -d mindflow -f mindflow_backup_YYYYMMDD.dump`；生成 SHA-256 校验并保存在仓库外/加密存储。
2. **备份完整性检查**：`pg_restore --list backup.dump > /dev/null` 验证可读；在隔离库执行恢复验证抽查表数量/行数（users、tasks、任何既有业务表）。
3. **执行前只读检查**：`migration_preflight` 仅 8 项待迁移且无分叉；`makemigrations --check --dry-run` 无变更；`openapi_snapshot --check` 通过；记录当前代码 commit 与工作区状态。
4. **克隆库演练**：将备份恢复到隔离库，`DATABASE_URL=<克隆库> python manage.py migrate --noinput`，执行 `migrate --plan` 核对实际顺序、`manage.py check`、`pytest -q`、只读业务查询；隔离库验证成功后才考虑开发库。
5. **执行顺序**：由 Django 迁移图自动拓扑排序；本阶段只读 `migrate --plan` 实际输出顺序为：`external_messages.0001` → `external_messages.0002` → `tasks.0001` → `tasks.0002` → `projects.0001` → `external_messages.0003` → `external_messages.0004` → `tasks.0003`（`tasks.0003` 依赖 `projects.0001` 与 `external_messages.0003`；未执行任何迁移）。
6. **失败处理**：停止后续迁移、保留完整日志与迁移状态（`showmigrations`）、不手工改 `django_migrations`；使用备份恢复到隔离环境分析后前向修复或整库恢复。
7. **回滚/前向修复**：隔离库已验证 M7/M7.2 的可逆迁移（0004 回滚删除授权/事件表并重迁恢复）；对含真实数据的库优先整库备份恢复，禁止为了回滚删除业务数据。
8. **一致性检查**：`migration_preflight` pending=0；关键表沿用既有数据；健康检查 `/api/v1/health/` 返回 database ok；授权列表/任务/项目/消息接口烟雾返回 200（需测试凭据，不在报告中记录）。
9. **停机与恢复**：在维护窗口短暂停止 Gunicorn/worker 写入（或至少停止 worker 与写入客户端），执行 migrate 与验证后恢复；预计迁移持续时间主要取决于既有表行数，8 项均为小型结构变更，开发库应秒级；生产需先测量。

> **需用户明确批准后才能执行开发库迁移；本阶段未执行。**

## 4. 后端部署配置检查

| 项目 | 现状 | 结论 |
| --- | --- | --- |
| 生产 settings | `config/settings/prod.py`：`DEBUG=False`、`ENVIRONMENT=production`、强制 `SECURE_SSL_REDIRECT=True`、`SECURE_PROXY_SSL_HEADER=("HTTP_X_FORWARDED_PROTO","https")`、HTTPS cookies、HSTS 1 年（含子域/preload）、nosniff、`X_FRAME_OPTIONS=DENY` | 已验证（`production_checks` 13 项测试通过） |
| 启动时配置校验 | `validate_production_config` 要求：SECRET_KEY ≥50 且非占位、DATABASE_URL 显式 PostgreSQL 非默认开发地址、CACHE_URL 必须 `redis://`/`rediss://`、ALLOWED_HOSTS 非空且无 `*` | 已验证（fail-fast） |
| 当前开发 `.env` | `DEBUG=True`、`ALLOWED_HOSTS=['*']`、APP_VERSION `0.1.0`、开发库默认地址；`.env` 不入库，未输出值 | **不可用于生产**；部署需新建生产环境变量/密钥管理 |
| Secret Key / DeepSeek Key | 服务端环境变量（开发 `.env` 中 DeepSeek Key 存在，未输出）；Android 不持有 DeepSeek Key | 已验证机制；生产密钥需用户在部署时注入/轮换 |
| 数据库 | PostgreSQL（psycopg 3.3.10），`CONN_MAX_AGE=60`；未配置 PgBouncer 连接池 | 已验证连接；连接池缺省为每 Django worker 长连接，2 workers 下可接受；高并发需评估 pgbouncer |
| Redis / Cache | 代码支持 `CACHE_URL` Redis；**生产配置强制 CACHE_URL 为 Redis**；当前本地未运行 Redis（开发用 locmem） | 存在部署前置依赖：目标服务器需部署 Redis 并配置 URL/TLS/认证 |
| Qdrant / BGE ONNX | `MEMORY_VECTOR_ENABLED=False` 默认关闭；本机端口 6333/8123 未监听；关键词检索可独立工作，向量失败有降级逻辑 | 默认部署无需常驻 Qdrant/BGE；启用向量需额外内存与服务运维 |
| CORS | 未安装 `django-cors-headers`，无 CORS 配置；Android 原生客户端/同源后台管理不受影响 | 如未来浏览器 SPA 跨域访问需引入并白名单；当前非阻塞 |
| CSRF | Django CSRF 中间件启用；`CSRF_TRUSTED_ORIGINS` 从环境变量读取（prod HTTPS cookie）；API 使用 JWT Bearer，不依赖 Cookie | 基本就绪；生产需配置实际 HTTPS 域名到 CSRF_TRUSTED_ORIGINS（若使用 Django Admin） |
| HTTPS | 无内置 TLS 终止，依赖反向代理（Nginx/Caddy）+ `SECURE_PROXY_SSL_HEADER`；Android release 构建配置要求 `https://` 且 main `network_security_config` 禁止明文 | 理论可行未验证目标服务器证书/代理配置；**需用户提供域名与证书** |
| 静态文件 | `STATIC_ROOT=backend/staticfiles`，未引入 WhiteNoise；需反向代理 serve `/static/` 或 `collectstatic` + Nginx | 存在部署配置项（文档化，不阻塞 API；Django Admin 样式需要） |
| 日志 | `LOGGING` 仅 console handler（标准格式含 request_id）；不含正文/Token/密码；无集中日志/轮转配置 | 需 systemd journald / 容器日志或 logrotate；建议保留 30 天；已验证日志内容规则（不打印正文） |
| 健康检查 | `GET /api/v1/health/` 无认证，检查 DB SELECT 1，返回 status/version/environment/database；`tests/test_health.py` 通过 | 已验证（自动化）；部署烟雾待目标机 |
| 超时与重试 | DeepSeek `AI_TIMEOUT=60`；DB `CONN_MAX_AGE=60`；Android 连接 10s/读 75s/写 30s；AnalysisRun 有最大尝试次数与退避；DeepSeek 4xx/402 不重试 | 已验证配置；需生产实测网络出站 |
| 进程管理 | 未提供 systemd/Docker 部署文件（仅文档命令）；需运行 Gunicorn、Analysis Worker (`process_analysis_runs --loop`)、Memory 相关 worker/timer（`process_memory_extraction_jobs`、`process_memory_operations`、`run_memory_dreaming`、可选 vectors） | **理论可行未验证**；需用户/运维提供 systemd 或容器编排；无生产修改 |
| 资源限制 | 无 cgroup/容器 memory limit 配置 | 需在目标机设置（见 §5） |
| 错误监控 | 无 Sentry/APM 集成；仅有日志与 observability API | 存在可观测性缺口（非阻塞，可后续接入） |
| 备份 | 无自动备份脚本/cron；文档提供 `pg_dump` 方案 | 需运维配置每日备份、保留与恢复演练（**需用户批准/配置**） |
| 生产服务器实际配置 | 未提供 4C/4GB 目标机器访问与实测数据 | **被外部条件阻塞/未验证**；本阶段未连接任何生产服务器 |

## 5. 4 核 4 GB 资源评估

| 组件 | 常驻内存估算 | 建议 |
| --- | --- | --- |
| Django + Gunicorn（2 workers） | 250–450 MB | `--workers 2 --timeout 90 --max-requests` 周期回收；单 worker 内存 150–250MB |
| PostgreSQL 16 | 512 MB–1 GB | shared_buffers 256MB、effective_cache_size 1GB、work_mem 适度；开启每日备份 |
| Redis（生产配置要求） | 50–150 MB | maxmemory 128–256MB、allkeys-lru 或仅缓存用途 |
| Analysis worker（`process_analysis_runs --loop --sleep 10 --limit 20`） | 150–300 MB | 单进程，避免并发多 worker 重复占用；LLM 调用在外部不占本机大内存 |
| Memory extraction/operations/dreaming workers | 每个 100–200 MB | 用 timer 错峰或单次 `--once` 运行，避免长期多进程常驻 |
| Qdrant（仅启用向量） | 200–500 MB | 默认 `MEMORY_VECTOR_ENABLED=false` 不常驻 |
| BGE ONNX embedding（仅启用向量） | 300–600 MB | CPU 推理内存峰值较高；4GB 机器建议不启用或独立机器/按需 |
| 系统 + 日志 + 安全余量 | 500 MB–1 GB | 保留 ≥15–20% 空闲内存与磁盘余量 |

**结论**：
- **默认配置（关闭向量/Qdrant/BGE）**：预计常驻约 1.2–2.2 GB，4C4GB **理论可行**；需实测 PostgreSQL + 2 Gunicorn + Analysis Worker + Redis 同时运行的峰值。**未验证**。
- **启用 Qdrant+BGE+多个常驻 worker**：预计 2.5–3.5 GB+，4GB 内存竞争风险高，可能导致 swap/OOM；建议保持向量关闭，或拆分到独立机器/容器并设内存限制。
- **高并发风险**：2 Gunicorn workers 处理 Web 请求时，长耗时 AI 对话/分析会在 worker 内占用线程；Analysis 通过 DB worker 解耦（ingest 不同步调模型），但 SSE/同步 AI 聊天接口仍可能占满 worker；高并发前需压测并考虑异步/更多 worker（需更多内存）。
- DeepSeek 调用为外部 API（不占本机 GPU）；需关注出口网络、超时与 Token 成本监控。

## 6. 分类汇总

**已验证**：迁移只读预检 37 applied / 8 pending / 无分叉；8 项迁移内容审查；隔离库历史迁移前向/回滚/重迁；生产配置 fail-fast 测试 13 项；健康检查自动化；`manage.py check`、`makemigrations --check`、`openapi_snapshot --check`；本地备份/恢复命令流程文档化；DeepSeek Key 仅服务端且存在性校验。

**理论可行但未验证**：4C4GB 默认配置部署；Nginx/Caddy TLS 终止与静态文件；systemd/容器进程管理；生产级 PostgreSQL 参数与备份 cron；生产真实流量/并发性能；Redis 集成运行（本地未起 Redis）。

**存在风险**：启用向量 + BGE 在 4GB 的内存压力；无自动化备份与错误监控；无连接池；开发 `.env` 为 DEBUG/`ALLOWED_HOSTS=['*']`，且 `APP_VERSION=0.1.0`；`.env` 若误用 prod 启动会被 fail-fast 阻断；静态文件无 WhiteNoise；迁移 `tasks.0002/0003` 在生产大表上索引/约束创建可能短暂锁表，需维护窗口。

**被外部条件阻塞**：真实目标服务器配置/访问缺失（无法实测）；真实 HTTPS 域名/证书未提供；Redis 服务未部署；开发数据库迁移需用户批准；真实钉钉 E2E 需用户授权（G2）。

**需要用户批准/操作**：批准开发库迁移；提供服务端密钥/SECRET_KEY/DeepSeek Key/Redis 配置/域名证书；创建正式 Android 签名密钥（用户管理，不在仓库/聊天中暴露）；确认生产维护窗口与备份位置；确认是否启用向量能力。
