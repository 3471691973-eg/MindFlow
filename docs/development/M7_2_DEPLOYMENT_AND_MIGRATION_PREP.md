# M7.2 数据库迁移与部署准备

> 日期：2026-12-15
> 状态：已准备（开发库未迁移；隔离库已通过迁移/回滚验证）
> 相关：[M7.2 验收报告](../integrations/M7_2_REAL_BUSINESS_LOOP_ACCEPTANCE_REPORT.md) · [数据库文档](../database/DATABASE.md) · [WORKFLOW](WORKFLOW.md)

## 1. 开发数据库只读检查结果

执行命令（只读，不会执行迁移）：

```bash
cd backend
.venv/Scripts/python.exe manage.py migration_preflight
```

2026-12-15 实际结果摘要：

- 数据库：PostgreSQL，`127.0.0.1:5432`，数据库名 `mindflow`（报告不包含凭据）。
- 已应用迁移：37。
- 待应用迁移（8 个）：
  - `external_messages.0001_initial`
  - `external_messages.0002_messageinsight`
  - `external_messages.0003_aiinsight_analysisfeedback_analysisrun_and_more`
  - `external_messages.0004_conversationauthorization_and_more`
  - `projects.0001_initial`
  - `tasks.0001_initial`
  - `tasks.0002_task_ai_generated_task_client_request_id_and_more`
  - `tasks.0003_task_assignee_name_task_assignee_type_and_more`
- 迁移分叉（leaf conflicts）：无。
- 迁移前必须备份：是。

> 本轮未对开发数据库执行 `migrate`。需用户明确批准后在维护窗口执行。

## 2. 迁移前准备

1. 确认代码版本与备份：
   ```bash
   pg_dump -Fc -h 127.0.0.1 -p 5432 -U <user> -d mindflow -f mindflow_backup_YYYYMMDD.dump
   ```
   备份文件加密存放，不提交到代码仓库。
2. 运行只读预检并确认只有预期待迁移项：
   ```bash
   python manage.py migration_preflight
   python manage.py makemigrations --check --dry-run
   python manage.py openapi_snapshot --check
   ```
3. 建议先在开发库的**克隆隔离库**执行迁移并运行烟雾验证：
   ```bash
   # 使用 DATABASE_URL 指向隔离库，不修改 .env
   python manage.py migrate --noinput
   python manage.py check
   pytest -q
   ```
4. 确认 Qdrant / BGE Embedding 是否启用（`MEMORY_VECTOR_ENABLED` 默认 false）；如启用，备份 Qdrant collection 或准备 `reconcile_memory_vectors`/`sync_memory_vectors` 重建。

## 3. 迁移执行顺序（由 Django 迁移图自动排序）

实际依赖顺序（以 `migrate --plan` 为准）：

1. `projects.0001_initial`（新增 projects 表）
2. `tasks.0001_initial` → `tasks.0002_*`（旧任务表；若尚未应用）
3. `external_messages.0001_initial` → `0002_messageinsight` → `0003_aiinsight_analysisfeedback_analysisrun_and_more` → `0004_conversationauthorization_and_more`
4. `tasks.0003_task_assignee_name_task_assignee_type_and_more`（依赖 projects 与 tasks.0002）

执行命令（**仅在获得批准后**）：

```bash
python manage.py migrate --noinput
```

## 4. 迁移后验证命令

```bash
python manage.py migration_preflight        # pending_count 应为 0
python manage.py check
python manage.py openapi_snapshot --check
pytest -q                                    # 使用隔离测试库
# 接口烟雾（示例，需有效账号/令牌）
curl -s http://127.0.0.1:8000/api/v1/health/
```

业务验证：
- `GET /api/v1/messages/conversation-authorizations` 返回 200 且默认未授权语义正常。
- `POST /api/v1/messages/conversation-authorizations/sync` 可同步会话；
- `GET /api/v1/messages/intelligence/observability` 返回 200 且不影响既有数据。
- 既有 `GET /api/v1/tasks/`、`/api/v1/projects/`、`/api/v1/messages/` 正常。

## 5. 回滚限制与恢复方式

- M7/M7.2 迁移均为**新增列（可空/带默认值）或新增表**，无破坏性删除；但 `external_messages.0004` 回滚会删除授权配置与审计事件表（需重新授权）。
- 隔离库已验证的回滚顺序：
  1. `migrate tasks 0002_task_ai_generated_task_client_request_id_and_more`（移除 Task 新增列）
  2. `migrate external_messages 0003_aiinsight_analysisfeedback_analysisrun_and_more`（移除授权表）
  3. `migrate external_messages 0002_messageinsight`（移除 M7 表/列，如需要）
  4. `migrate projects zero`（仅在依赖已回滚后）
- 对包含真实数据的开发/生产库，回滚优先使用**迁移前备份恢复**，禁止为了回滚删除业务数据。
- 不得手工修改 `django_migrations` 表；迁移失败应先止损、保留日志、从备份恢复到独立环境分析。

## 6. 4 核 / 4GB 云服务器部署准备（评估，不含实际部署）

> 本轮未执行任何生产部署或生产配置修改。以下为估算与建议，需在目标机器实测。

| 组件 | 预计常驻内存 | 建议 |
| --- | --- | --- |
| Django + Gunicorn（2 workers） | 250–450 MB | `--workers 2 --timeout 90`，按需调整 |
| PostgreSQL 16 | 512 MB–1 GB | 共享缓冲区 256 MB；定期备份 |
| Qdrant | 200–500 MB（启用向量时） | 默认 `MEMORY_VECTOR_ENABLED=false` 时可暂不常驻 |
| BGE ONNX Embedding 服务 | 300–600 MB（启用向量时） | 本地 CPU 推理；按需启动/与 Web 同机注意内存 |
| Worker（analysis runs） | 150–300 MB | `process_analysis_runs --loop --sleep 10 --limit 20` |
| Worker（memory extraction/dreaming/operations） | 每个 100–200 MB | 错峰运行，避免同时启动过多进程 |
| 系统 / 日志 / 安全余量 | 500 MB+ | 保留至少 15–20% 内存与磁盘余量 |

建议：
- 4GB 机器上建议 2 个 Gunicorn worker + 1 个 analysis worker + 1 个 memory worker；向量功能如非必需保持关闭，或按需单独进程运行并在内存紧张时降级为关键词检索（已有降级逻辑）。
- DeepSeek 调用为外部 API，不在本机占用 GPU/内存，但需配置超时、重试与 token 用量监控。
- Android API 地址通过构建参数 `-PapiBaseUrl=https://<domain>/api/v1/` 注入，生产必须 HTTPS；不要使用明文 HTTP 或硬编码 IP。
- 日志：仅记录 request id/status/token/错误码，不记录消息正文、Token、密码；配置 logrotate；应用日志保留 30 天。
- 备份：每日 `pg_dump` 保留 7 天；若启用 Qdrant，定期快照或使用 `reconcile_memory_vectors` 从 PostgreSQL 重建（PostgreSQL 是唯一事实源）。
- 监控：使用现有 `GET /api/v1/messages/intelligence/observability` 与健康检查，无需引入额外监控平台；可结合 systemd/journald 与 cron 检查。
