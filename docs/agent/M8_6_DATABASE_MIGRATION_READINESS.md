# M8.6 数据库迁移准备报告

> 日期：2026-12-15
> 结论：**隔离库演练与数据兼容性 PASS；开发库迁移 BLOCKED（未获批准，未执行）；备份工具前置条件未满足（本地便携 PostgreSQL 缺少 pg_dump/pg_restore）**

## 1. 开发数据库当前状态（只读检查）

| 项 | 结果 |
| --- | --- |
| 数据库类型/版本 | PostgreSQL **16.16**（Django `django.db.backends.postgresql`，主机 127.0.0.1:5432，库名 `mindflow`；报告不含凭据） |
| 已应用迁移 | **37**（auth 12、token_blacklist 12、admin 3、memory 3、contenttypes 2、users 2、ai 2、sessions 1） |
| 待执行迁移 | **10**（见下表） |
| 迁移分叉/冲突 | `migration_preflight`：`leaf_conflicts = {}`，无分叉；`makemigrations --check --dry-run`：No changes detected |
| 数据变更脚本 | 无 RunPython/RunSQL；均为新增表、新增列/索引/约束/元数据 choices |
| 不可逆前向操作 | 无字段/表删除或类型破坏；回滚会删除新增表/列（含真实数据时不可随意回滚） |
| 本轮是否执行开发库迁移 | **否** |

### 待迁移清单（10 项）

| Migration | 操作概要 | 依赖/顺序 | 风险 |
| --- | --- | --- | --- |
| `agent.0001_initial` | 新建 12 张 `agent_*` 表、索引、约束 | 依赖 users | 新空表；无旧数据影响 |
| `agent.0002_approvalrequest_grant_approvalrequest_grant_version_and_more` | `agent_tool_grants` 新增 `version`（默认1）；`agent_approvals` 新增 `plan_version`（默认0）、`grant` 可空 FK、`grant_version`（默认0） | 依赖 agent.0001 | 新表加字段，无数据风险；回滚删该 4 字段 |
| `external_messages.0001_initial` | 新建 MessageSource/ExternalMessage/MessageSyncRecord 等 | users | 新空表 |
| `external_messages.0002_messageinsight` | 新建 MessageInsight | users | 新空表 |
| `tasks.0001_initial` | 新建 Task | users | 新空表（开发库此前 tasks app 无已应用迁移） |
| `tasks.0002_task_ai_generated_task_client_request_id_and_more` | Task 新增 4 列（默认值/可空）、status choices、索引/条件唯一约束 | external_messages.0002, tasks.0001, users | 开发库当前无 tasks 表数据；若其它环境已有旧 Task 表需注意默认值回填/索引短锁与 client_request_id 冲突（新增列初始 NULL 不冲突） |
| `projects.0001_initial` | 新建 Project（ArrayField keywords） | users | 新空表 |
| `external_messages.0003_aiinsight_analysisfeedback_analysisrun_and_more` | 新建 6 张 M7 表；ExternalMessage 新增 6 列（可空/默认值）；索引/约束 | external_messages.0002, projects.0001, tasks.0002, users | 开发库当前无 external_messages 表数据；若存在历史大表需维护窗口并检查锁 |
| `external_messages.0004_conversationauthorization_and_more` | 新建 ConversationAuthorization/Event 表 | external_messages.0003, users | 新空表；回滚删除授权/审计 |
| `tasks.0003_task_assignee_name_task_assignee_type_and_more` | Task 新增 5 列（可空/默认）、项目 FK、索引 | external_messages.0003, projects.0001, tasks.0002, users | 新表加列；回滚删除 |

> 实际依赖顺序由 Django 迁移图决定（隔离库 forward 成功）；无重复/冲突迁移。

## 2. 隔离库演练（实际执行，未触碰开发库）

隔离库：`mindflow_m8_6_mig`（模拟开发库旧结构）与 `mindflow_m8_6_restore`（恢复验证）。演练后已清理。

1. **模拟开发库结构**：在隔离库使用 `MigrationExecutor` 仅应用开发库当前 37 条已应用迁移（保持 10 项待迁移未应用），成功。
2. **旧数据种子**：创建旧用户 `legacy_m86` 与 `MemoryEntry`（偏好类）作为既有业务数据。
3. **Forward 完整迁移**：执行全部 10 项待迁移 + Django check 通过；验证：
   - 旧用户/旧 MemoryEntry 保留（1/1）；
   - 新模型可用：创建/查询 Project（1）、Task（1）、MessageSource + ConversationAuthorization（1）、ExternalMessage（1）、ToolDefinition（25 同步）、AgentRun（1）均成功。
4. **回滚（允许范围）**：按逆依赖顺序执行：
   `migrate agent zero` → `migrate tasks 0002_...`（撤销 tasks.0003）→ `migrate external_messages 0003_...`（撤销 0004）→ `migrate external_messages 0002_messageinsight`（撤销 0003）→ `migrate tasks 0001_initial`（撤销 0002）→ `migrate tasks zero` → `migrate external_messages 0001_initial`（撤销 0002）→ `migrate external_messages zero` → `migrate projects zero`。
   结果：`agent_runs`/`external_messages`/`projects` 表均不存在（回滚成功）；`memory_entries` 仍存在；旧用户/旧 MemoryEntry 保留。说明：回滚会删除新增表中数据（属预期），因此真实库回滚优先用备份恢复而非业务库回滚。
5. **重新迁移**：再次 `migrate --noinput` 成功，`agent_runs`/`external_messages`/`projects` 表恢复；旧数据仍保留。
6. **备份与恢复验证（数据逻辑层）**：
   - 工具检查：本地便携 PostgreSQL 目录只有 `initdb/pg_ctl/postgres`，**无 `pg_dump`/`pg_restore`/`psql`**，系统 PATH 亦无；因此无法在本机执行原生 `pg_dump` 物理备份演练。
   - 使用 Django `dumpdata` 导出 synthetic/legacy 数据（users、memory、projects、tasks、external_messages、agent；8 个对象，临时 JSON 文件演练后删除），在全新隔离库 `mindflow_m8_6_restore` 执行完整 migrate 后 `loaddata` 恢复；恢复后验证旧用户、旧 MemoryEntry、备份验证 Project/Task/ConversationAuthorization/ExternalMessage、AgentRun 均存在（1/1/1/1/1/1/1）。证明当前 schema/序列化数据兼容与逻辑恢复可行；**不等同于 PostgreSQL 物理备份验证**。

## 3. 备份方案与恢复验证要求（执行开发库迁移前必须满足）

1. 在目标环境安装匹配版本 PostgreSQL 客户端工具（`pg_dump`/`pg_restore`）；本轮便携安装缺失，是迁移前必须补齐的前置条件。
2. 备份命令（批准后、维护窗口）：
   ```bash
   pg_dump -Fc -h 127.0.0.1 -p 5432 -U <user> -d mindflow -f mindflow_backup_YYYYMMDD.dump
   sha256sum mindflow_backup_YYYYMMDD.dump
   pg_restore --list mindflow_backup_YYYYMMDD.dump > /dev/null
   ```
3. 恢复验证：将备份恢复到临时隔离库验证可恢复（表/行数/关键旧数据抽查）；确认备份可读、非空、校验和一致、存放仓库外/加密存储。
4. 迁移执行前：只读 `migration_preflight`、`makemigrations --check --dry-run`、`openapi_snapshot --check`；停止写入/Worker；在克隆库完整演练 forward + 应用烟雾。
5. 迁移失败：停止后续、保留日志、不手工改 `django_migrations`；从备份恢复到隔离环境分析后前向修复或整库恢复（含真实数据时不随意反向迁移删表）。
6. 迁移后验证：pending=0；`manage.py check`；`/api/v1/health/`；关键旧数据表行数对比；M7/M8 新接口烟雾；保留迁移记录/时间/执行人。

## 4. 迁移风险与结论

- 风险：开发库当前无 M7/M8 表数据，10 项迁移主要为创建新表/新列，结构风险低；若其它目标环境已有旧 `tasks` 表/消息大表，`tasks.0002/0003`、`external_messages.0003` 的索引/约束/加列可能短暂锁表，应安排维护窗口并监控；回滚会删除新增表数据，必须依赖迁移前备份；当前便携环境缺少 `pg_dump` 是流程阻塞项。
- **是否具备申请开发库迁移批准的条件**：**具备提交申请的条件（迁移清单、依赖、隔离 forward/rollback/reapply 与旧数据兼容已验证），但批准前需补齐原生 PostgreSQL 备份工具并生成/校验一份开发库备份；当前不申请自动执行，未对开发库执行任何迁移。**
