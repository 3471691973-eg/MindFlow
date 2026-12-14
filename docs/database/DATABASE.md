# MindFlow 数据库设计规范

> 状态：已设计（2026-12-11 DWS 校正；消息/任务表尚未实现）
> 数据库：**PostgreSQL 16**（决策见 [ADR-0001](../decisions/0001-use-postgresql.md)）
> ORM：Django ORM + migrations
> 相关：[API 契约](../api/API_CONVENTIONS.md) · [总体架构](../architecture/OVERVIEW.md) · [安全规范](../security/SECURITY.md)

---

## 1. 选型结论

选择 PostgreSQL 16，而不是 MySQL 8，原因：

1. **JSONB**：通知元数据、平台原始字段、AI 结构化输出需要半结构化存储，JSONB 可索引、可查询，比 MySQL JSON 更成熟。
2. **约束与索引能力**：部分唯一索引（`WHERE deleted_at IS NULL`）、表达式索引、GIN 索引，直接支撑“软删除 + 去重”的设计。
3. **事务与一致性**：更强的标准 SQL 支持，复杂查询与并发控制更可预期。
4. **Django 生态**：`JSONField`、`ArrayField`、`ExclusionConstraint` 等能力完整。
5. **中文检索**：MVP 用 `icontains`；后续可接 `pg_trgm` 或中文分词扩展，路径清晰。

代价与缓解：

- 国内部分云厂商的 PostgreSQL 托管成熟度不如 MySQL → 选型时确认托管服务、备份、监控、连接池能力。
- 团队若更熟悉 MySQL → 通过 ORM 隔离大部分差异；但 JSONB 与部分索引能力不可完全替代，**不建议为熟悉度牺牲设计**。

> 该决策为项目基线。若部署环境只能提供 MySQL，需要新增 ADR 重新评估，不能私自切换。

---

## 2. 命名规范

| 对象 | 规则 | 示例 |
| --- | --- | --- |
| 表 | 小写复数 `snake_case`，全局唯一，不加 app 前缀 | `users`、`external_messages`、`ai_messages` |
| 字段 | 小写 `snake_case` | `received_at`、`ai_status` |
| 主键 | 统一 `id` | `id` |
| 外键 | `<关联实体>_id` | `user_id`、`source_id` |
| 布尔 | `is_` / `has_` 前缀 | `is_enabled`、`ai_generated` |
| 时间 | `_at` 后缀，`timestamptz` | `created_at`、`completed_at` |
| 软删除 | `deleted_at` | `deleted_at IS NULL` 表示未删除 |
| 索引 | `idx_<table>_<cols>` | `idx_external_messages_user_received` |
| 唯一约束 | `uq_<table>_<cols>` | `uq_external_messages_source_external` |
| 检查约束 | `ck_<table>_<rule>` | `ck_tasks_status` |
| Django app | 小写复数 | `users`、`messages`、`tasks` |

禁止：

- 使用 SQL 保留字作为表/字段名（如 `order`、`user`、`group`）。
- 用拼音或缩写命名（`xxjl`、`msg_tb`）。
- 同一含义出现多个名字（`user` / `uid` / `owner` 混用）。

---

## 3. 数据类型与约定

| 场景 | 类型 | 说明 |
| --- | --- | --- |
| 主键 | `bigint`（Django `BigAutoField`） | API 中以 JSON number 返回 |
| 外键 | `bigint` | 必须建索引（Django 默认） |
| 短文本 | `varchar(n)` | 明确上限；不使用无上限 `varchar` |
| 长文本 | `text` | 消息正文、AI 内容；配合 CHECK 限长 |
| 时间 | `timestamptz` | 全部 UTC；禁止 `timestamp without time zone` |
| 日期 | `date` | 仅纯日期语义；当前无 |
| 布尔 | `boolean` | 禁止用 `char(1)`/`int` 模拟 |
| 金额/成本 | `numeric(12,6)` | 不用 float；API 未来以字符串返回 |
| 枚举 | `varchar(20)` + CHECK | MVP 不用 PostgreSQL ENUM，便于迁移 |
| 半结构化 | `jsonb` | 仅限非核心查询字段；禁止存密钥 |
| 哈希 | `char(64)` | SHA-256 十六进制 |
| 客户端幂等键 | `uuid` | 服务端生成主键，客户端只提供幂等键 |

### 3.1 时间

- 统一存 UTC；Django 设置 `USE_TZ=True`、`TIME_ZONE="UTC"`。
- 用户时区存 `users.timezone`，仅用于展示和 AI 上下文。
- 展示转换在客户端完成；服务端不得混用本地时间。
- 所有业务表包含 `created_at`、`updated_at`；`updated_at` 由应用层或触发器维护（MVP 用 Django `auto_now`）。

### 3.2 主键策略

- 使用自增 `bigint`，简单、索引友好、与移动端 `Long` 兼容。
- 不使用 UUID 作为主键（随机 UUID 索引局部性差；UUIDv7 可后续评估）。
- 对外暴露的 ID 无语义；客户端不得假设连续或可预测。
- 客户端离线创建的实体使用独立 `client_message_id` / `client_request_id` 做幂等，不参与主键。

### 3.3 金额与置信度

- `confidence` 用 `numeric(3,2)`，范围 `0.00`–`1.00`。
- 成本估算用 `numeric(12,6)`，只是估算，以供应商账单为准。
- 禁止用 float/double 存金额。

---

## 4. 关系与用户隔离

```mermaid
erDiagram
    USERS ||--o{ PLATFORM_CONNECTIONS : owns
    USERS ||--o{ MESSAGE_SOURCES : owns
    USERS ||--o{ EXTERNAL_MESSAGES : owns
    USERS ||--o{ SYNC_RECORDS : owns
    USERS ||--o{ AI_CONVERSATIONS : owns
    USERS ||--o{ AI_USAGE_LOGS : owns
    USERS ||--o{ TASKS : owns
    USERS ||--o{ USER_MEMORIES : owns

    PLATFORM_CONNECTIONS ||--o{ MESSAGE_SOURCES : "authorizes"
    PLATFORM_CONNECTIONS ||--o{ SYNC_RECORDS : "produces"
    MESSAGE_SOURCES ||--o{ EXTERNAL_MESSAGES : "contains"
    MESSAGE_SOURCES ||--o{ SYNC_RECORDS : "produces"

    AI_CONVERSATIONS ||--o{ AI_MESSAGES : contains
    EXTERNAL_MESSAGES ||--o{ TASKS : "source of"
    EXTERNAL_MESSAGES ||--o{ USER_MEMORIES : "source of"
```

规则：

- 每张用户数据表都有 `user_id`，包括 `ai_messages`（冗余但便于隔离与索引）。
- 所有查询必须从 `request.user` 出发；禁止接受客户端传入的 `user_id` 作为过滤条件。
- 跨用户访问统一返回 404（不返回 403，避免泄露资源存在性）。
- 外键默认 `ON DELETE RESTRICT`；用户删除走显式清理流程，不依赖级联误删。
- `ai_messages.user_id` 必须与其会话的 `user_id` 一致，由服务层保证；测试覆盖。

---

## 5. 表结构

> 以下为逻辑设计，具体字段定义以 models 与 migrations 为准。
> 业务表默认包含 `created_at`、`updated_at`（下文不再重复时以表注明为准）；纯追加日志表 `ai_usage_logs` 只有 `created_at`，不可变。

### 5.1 `users` — 用户

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `id` | bigint | PK | |
| `username` | varchar(30) | NOT NULL, UNIQUE | 登录标识；保存前转小写 |
| `email` | varchar(254) | NULL, UNIQUE | 可选；提供时转小写 |
| `password` | varchar(128) | NOT NULL | Django 哈希，不存明文 |
| `display_name` | varchar(50) | NOT NULL, default '' | |
| `timezone` | varchar(64) | NOT NULL, default 'Asia/Shanghai' | IANA 时区 |
| `is_active` | boolean | NOT NULL, default true | |
| `is_staff` | boolean | NOT NULL, default false | 仅内部管理 |
| `is_superuser` | boolean | NOT NULL, default false | |
| `date_joined` | timestamptz | NOT NULL | |
| `last_login` | timestamptz | NULL | |
| `created_at` / `updated_at` | timestamptz | NOT NULL | |
| `deleted_at` | timestamptz | NULL | 账号注销标记 |

自定义用户模型：`AbstractBaseUser + PermissionsMixin`，`USERNAME_FIELD = "username"`。
迁移 `users.0002` 增加 username（可空→回填→唯一非空），并将 email 改为可空唯一；当前开发库 0 用户。

索引：`UNIQUE (username)`；`UNIQUE (email)`。

### 5.2 `platform_connections` — 平台连接

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `id` | bigint | PK | |
| `user_id` | bigint | FK users, NOT NULL | |
| `platform` | varchar(20) | NOT NULL, CHECK | `dingtalk` / `feishu` |
| `display_name` | varchar(100) | NOT NULL | 用户可见名称 |
| `external_account_id` | varchar(128) | NULL | 平台账号标识 |
| `credentials_encrypted` | text | NOT NULL | Fernet 密文，禁止明文 |
| `status` | varchar(20) | NOT NULL, default 'pending' | `pending/active/expired/revoked/error` |
| `config` | jsonb | NOT NULL, default '{}' | 非敏感配置 |
| `last_verified_at` | timestamptz | NULL | |
| `deleted_at` | timestamptz | NULL | |

约束/索引：

- 部分唯一：`(user_id, platform, external_account_id) WHERE deleted_at IS NULL AND external_account_id IS NOT NULL`
- `(user_id, status)`
- CHECK：`platform IN ('dingtalk','feishu')`

### 5.3 `message_sources` — 消息来源

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `id` | bigint | PK | |
| `user_id` | bigint | FK users, NOT NULL | |
| `kind` | varchar(30) | NOT NULL, CHECK | `android_notification/android_share/dingtalk/feishu` |
| `name` | varchar(100) | NOT NULL | 如“手机通知”“工作飞书” |
| `connection_id` | bigint | FK platform_connections, NULL, SET NULL | 平台来源关联 |
| `config` | jsonb | NOT NULL, default '{}' | 服务端适配器配置；Android 包白名单存客户端本地 |
| `is_enabled` | boolean | NOT NULL, default true | |
| `deleted_at` | timestamptz | NULL | |

约束/索引：

- 部分唯一：`(user_id, kind, name) WHERE deleted_at IS NULL`
- `(user_id, is_enabled)`
- CHECK：`kind` 枚举
- CHECK：`kind IN ('dingtalk','feishu')` 时 `connection_id` 应有值（应用层保证，MVP 不加复杂 CHECK）
- 首次消息入库时，服务端按 `(user_id, kind, 默认名称)` 自动创建来源记录；平台连接建立时创建对应来源。

### 5.4 `external_messages` — 外部消息

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `id` | bigint | PK | |
| `user_id` | bigint | FK users, NOT NULL | |
| `source_id` | bigint | FK message_sources, NOT NULL, RESTRICT | |
| `external_id` | varchar(255) | NULL | 平台/采集端稳定 ID |
| `client_message_id` | uuid | NULL | 客户端幂等键 |
| `app_package` | varchar(255) | NULL | 通知/分享来源包名 |
| `app_name` | varchar(100) | NULL | |
| `sender_name` | varchar(200) | NULL | |
| `sender_id` | varchar(255) | NULL | 平台发送者 ID |
| `conversation_id` | varchar(255) | NULL | 平台会话 ID |
| `conversation_title` | varchar(255) | NULL | |
| `content` | text | NOT NULL, CHECK length 1–20000 | 纯文本化正文 |
| `content_type` | varchar(20) | NOT NULL, default 'text' | MVP 仅 `text` |
| `received_at` | timestamptz | NOT NULL | 原始接收时间 |
| `dedup_hash` | char(64) | NOT NULL | 辅助去重 |
| `metadata` | jsonb | NOT NULL, default '{}' | 白名单字段 |
| `ai_status` | varchar(20) | NOT NULL, default 'pending' | `pending/processing/processed/failed/skipped` |
| `ai_processed_at` | timestamptz | NULL | |
| `deleted_at` | timestamptz | NULL | |

约束/索引：

```sql
-- 平台/采集端去重
CREATE UNIQUE INDEX uq_external_messages_source_external
  ON external_messages (source_id, external_id)
  WHERE external_id IS NOT NULL AND deleted_at IS NULL;

-- 客户端幂等
CREATE UNIQUE INDEX uq_external_messages_user_client
  ON external_messages (user_id, client_message_id)
  WHERE client_message_id IS NOT NULL;

CREATE INDEX idx_external_messages_user_received
  ON external_messages (user_id, received_at DESC)
  WHERE deleted_at IS NULL;

CREATE INDEX idx_external_messages_ai_pending
  ON external_messages (user_id, received_at)
  WHERE ai_status IN ('pending', 'failed') AND deleted_at IS NULL;

CREATE INDEX idx_external_messages_user_dedup
  ON external_messages (user_id, dedup_hash);

CREATE INDEX idx_external_messages_source
  ON external_messages (source_id, received_at DESC);
```

CHECK：`content_type IN ('text')`（P1 扩展时用新 migration）；`ai_status` 枚举；`char_length(content) BETWEEN 1 AND 20000`。

> metadata GIN 索引暂不建（MVP 不按 metadata 查询），P1 需要时再加。

> **统一消息事件字段（2026-12-14 已实现部分）**：`external_messages` 已新增 `conversation_type`（`group/direct/unknown`）与 `attachments`（JSON 元数据数组），`content_type` 支持 `text/image/file/link/rich/unsupported`。仍未落库的：
>
> - `source_device`：放在 `metadata` 白名单，只作非权威辅助信息；
> - `sync_status`：客户端 outbox/游标状态，不等同于服务端 `ai_status`，不入业务表；
> - 附件二进制：当前只保存元数据/下载引用，不保存文件本体。
>
> DWS 采集消息使用 `source=dingtalk` 的 `message_sources` 记录；**不保存钉钉 token**（token 只在 Android Keystore）。字段映射详见 [INTEGRATIONS §5.1](../architecture/INTEGRATIONS.md#51-统一消息事件字段映射)。任何后续落库变更必须先改 API 契约与本文档，再提供 migration 与回滚说明。
>
> **`message_sync_records`（2026-12-14 新增）**：记录 Android DWS 历史/实时同步状态（`source`、`mode`、`conversation_id`、`status`、`cursor`、计数、`complete`、错误）。它不保存消息正文或钉钉 token，仅用于同步进度/错误展示。

### 5.4.1 `message_insights` — AI 消息候选（2026-12-14 新增）

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `id` | bigint | PK | |
| `user_id` | bigint | FK users, NOT NULL | |
| `message_id` | bigint | FK external_messages, NOT NULL, CASCADE | |
| `kind` | varchar(20) | NOT NULL | `task/important/memory/project` |
| `title` | varchar(200) | NOT NULL | |
| `content` | text | NOT NULL, default '' | |
| `reason` | varchar(300) | NOT NULL, default '' | |
| `confidence` | double precision | NOT NULL, default 0 | 0–1 |
| `payload` | jsonb | NOT NULL, default '{}' | 结构化建议（due_at/priority/category 等） |
| `fingerprint` | char(64) | NOT NULL | 幂等指纹 |
| `status` | varchar(20) | NOT NULL, default 'pending' | `pending/confirmed/ignored` |
| `created_at` / `updated_at` | timestamptz | NOT NULL | |

约束：`UNIQUE (message_id, kind, fingerprint)`；状态与 kind CHECK；索引 `(user_id, status, created_at)`。候选不会自动生成任务或记忆，必须经确认接口。

### 5.5 `sync_records` — 同步记录

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `id` | bigint | PK | |
| `user_id` | bigint | FK users, NOT NULL | |
| `source_id` | bigint | FK message_sources, NULL, SET NULL | |
| `connection_id` | bigint | FK platform_connections, NULL, SET NULL | |
| `direction` | varchar(10) | NOT NULL | `pull` / `push` |
| `status` | varchar(20) | NOT NULL, default 'queued' | `queued/running/succeeded/failed/partial` |
| `cursor` | jsonb | NULL | 平台增量游标，仅适配器解释 |
| `items_fetched` | int | NOT NULL, default 0 | |
| `items_created` | int | NOT NULL, default 0 | |
| `error_code` | varchar(50) | NULL | |
| `error_message` | varchar(500) | NULL | 不含正文/凭证 |
| `started_at` | timestamptz | NULL | |
| `finished_at` | timestamptz | NULL | |

索引：`(user_id, created_at DESC)`、`(connection_id, status)`。

### 5.6 `ai_conversations` — AI 会话

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `id` | bigint | PK | |
| `user_id` | bigint | FK users, NOT NULL | |
| `title` | varchar(200) | NOT NULL, default '新对话' | |
| `model` | varchar(64) | NOT NULL | 服务端配置 |
| `status` | varchar(20) | NOT NULL, default 'active' | `active/archived` |
| `last_message_at` | timestamptz | NULL | |
| `created_at` / `updated_at` | timestamptz | NOT NULL | |
| `deleted_at` | timestamptz | NULL | 软删除 |

索引：`(user_id, last_message_at DESC)`；`(user_id, status)`。

### 5.7 `ai_messages` — AI 对话消息

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `id` | bigint | PK | |
| `conversation_id` | bigint | FK ai_conversations, NOT NULL, CASCADE | |
| `user_id` | bigint | FK users, NOT NULL | 冗余隔离字段 |
| `role` | varchar(20) | NOT NULL | `system/user/assistant` |
| `content` | text | NOT NULL | 失败 assistant 允许空字符串 |
| `status` | varchar(20) | NOT NULL, default 'completed' | `pending/completed/failed` |
| `client_message_id` | uuid | NULL | 客户端幂等 |
| `model` | varchar(64) | NULL | |
| `prompt_tokens` / `completion_tokens` / `total_tokens` | int | NULL | |
| `error_code` | varchar(50) | NULL | |
| `metadata` | jsonb | NOT NULL, default '{}' | reply_to、prompt_version、memory ids |
| `created_at` / `updated_at` | timestamptz | NOT NULL | |

约束/索引：

- 部分唯一：`(conversation_id, client_message_id) WHERE client_message_id IS NOT NULL`
- `(conversation_id, created_at)`；`(user_id, created_at DESC)`
- CHECK：`role`、`status` 枚举

### 5.8 `ai_usage_logs` — AI 用量

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `id` | bigint | PK | |
| `user_id` | bigint | FK users, NOT NULL | |
| `feature` | varchar(30) | NOT NULL | `chat/task_extraction/memory_extraction` |
| `model` | varchar(64) | NOT NULL | |
| `prompt_tokens` | int | NOT NULL, default 0 | |
| `completion_tokens` | int | NOT NULL, default 0 | |
| `total_tokens` | int | NOT NULL, default 0 | |
| `estimated_cost_usd` | numeric(12,6) | NOT NULL, default 0 | 估算值 |
| `request_id` | varchar(64) | NULL | 关联日志 |

索引：`(user_id, created_at DESC)`、`(feature, created_at)`。

保留：MVP 保留 180 天，后续可按天聚合；聚合任务 P1。

### 5.9 `tasks` — 任务

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `id` | bigint | PK | |
| `user_id` | bigint | FK users, NOT NULL | |
| `title` | varchar(200) | NOT NULL, CHECK 1–200 | |
| `description` | text | NULL, CHECK ≤ 5000 | |
| `status` | varchar(20) | NOT NULL, default 'todo' | `suggested/todo/doing/done/cancelled` |
| `priority` | varchar(10) | NOT NULL, default 'medium' | `low/medium/high` |
| `due_at` | timestamptz | NULL | |
| `source` | varchar(20) | NOT NULL, default 'manual' | `manual/ai_extraction` |
| `source_message_id` | bigint | FK external_messages, NULL, SET NULL | 字符串引用，避免循环依赖 |
| `ai_generated` | boolean | NOT NULL, default false | |
| `confidence` | numeric(3,2) | NULL, CHECK 0–1 | AI 置信度 |
| `completed_at` | timestamptz | NULL | |
| `client_request_id` | uuid | NULL | 创建幂等 |
| `metadata` | jsonb | NOT NULL, default '{}' | |
| `deleted_at` | timestamptz | NULL | |

约束/索引：

```sql
CREATE UNIQUE INDEX uq_tasks_user_client_request
  ON tasks (user_id, client_request_id)
  WHERE client_request_id IS NOT NULL;

CREATE INDEX idx_tasks_user_status_due
  ON tasks (user_id, status, due_at)
  WHERE deleted_at IS NULL;

CREATE INDEX idx_tasks_user_updated
  ON tasks (user_id, updated_at DESC)
  WHERE deleted_at IS NULL;

CREATE INDEX idx_tasks_source_message
  ON tasks (source_message_id);
```

CHECK：状态、优先级、长度、`completed_at IS NOT NULL` 与 `status='done'` 的一致性由服务层保证（MVP 不加复杂 CHECK，避免迁移困难）。

> **已实现差异（2026-12-14）**：当前模型 `source_message_id` 为 `bigint`（服务层校验归属），`confidence` 为 `double precision`，`source` 默认 `manual`；`metadata` 暂未落库；`client_request_id` 带部分唯一约束 `uq_tasks_user_client_request`。状态机已支持 `todo/doing/suggested → cancelled` 与 `todo/doing → done`。

### 5.10 `memory_entries` — 长期记忆条目

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `id` | bigint | PK | |
| `user_id` | bigint | FK users, NOT NULL | |
| `category` | varchar(20) | NOT NULL | 8 类：identity/study/goals/preference/people/constraint/stack/project |
| `text` | text | NOT NULL | 目标 40 汉字，服务层硬上限 120 字符 |
| `keywords` | varchar(50)[] | NOT NULL, default '{}' | 2–5 个关键词 |
| `importance` | smallint | NOT NULL, default 5, CHECK 1–10 | |
| `confidence` | double | NOT NULL, default 1.0, CHECK 0–1 | 服务端确定性置信度；自动写入时记录 |
| `status` | varchar(20) | NOT NULL, default 'active' | active/archived/superseded/expired |
| `source_type` | varchar(30) | NOT NULL, default 'user_stated' | user_stated/system_record/ai_inferred/history/pending_verification |
| `source_conversation_id` | bigint | FK ai_conversations, NULL, SET NULL | |
| `source_message_id` | bigint | FK ai_messages, NULL, SET NULL | |
| `evidence` | varchar(120) | NOT NULL, default '' | 服务层截断 60 字符 |
| `never_mention` | boolean | NOT NULL, default false | |
| `expires_at` | timestamptz | NULL | |
| `content_hash` | char(64) | NOT NULL | 规范化文本 SHA-256 |
| `superseded_by_id` | bigint | FK self, NULL, SET NULL | |
| `conflict_group` | uuid | NULL | 冲突分组扩展位 |
| `metadata` | jsonb | NOT NULL, default '{}' | |
| `created_at` / `updated_at` | timestamptz | NOT NULL | |
| `deleted_at` | timestamptz | NULL | |

约束/索引：

- 部分唯一：`(user_id, content_hash) WHERE status='active' AND deleted_at IS NULL`
- `(user_id, status, category, importance)`
- `(user_id, updated_at DESC)`；`(source_message_id)`
- GIN `keywords`
- CHECK importance 1–10

### 5.11 `memory_profiles` — 常驻 Profile

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `user_id` | bigint | OneToOne users, NOT NULL | 每用户一个当前 Profile |
| `content` | text | NOT NULL, default '' | 由 active 条目生成，≤1200 字符 |
| `version` | int | NOT NULL, default 0 | |
| `source_entry_ids` | jsonb | NOT NULL, default '[]' | 生成来源 |
| `generated_at` | timestamptz | NULL | |
| `created_at` / `updated_at` | timestamptz | NOT NULL | |

### 5.12 `memory_profile_snapshots` — Profile 版本

`user_id`、`version`、`content`、`source_entry_ids`、`reason`、`created_at`；保留最近 20 份。

### 5.13 `memory_settings` — 记忆设置

`user_id` OneToOne；`mode`（normal/readonly/off）；`created_at/updated_at`。默认 normal。

每用户可空覆盖（`null` 表示使用服务端默认）：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `auto_write_enabled` | boolean | 是否允许自动写入 |
| `auto_write_threshold` | double | 自动写入阈值（默认 0.85），CHECK 0–1 |
| `pending_threshold` | double | 待确认阈值（默认 0.60），CHECK 0–1 |
| `dreaming_enabled` | boolean | 是否允许 Dreaming |
| `retrieval_top_k` | smallint | 检索 Top-K 覆盖 |
| `max_active_entries` | int | active 条目上限覆盖 |

### 5.14 `memory_candidates` — 待确认候选

`user_id`、`category`、`text`、`keywords`、`importance`、`confidence`、`basis`（explicit/inferred）、`scope`（self/other/general）、`evidence`、`source_type`、`source_conversation_id`、`source_message_id`、`status`（pending/confirmed/rejected）、`content_hash`、`metadata`、`reviewed_at`、`created_at/updated_at`。
部分唯一：`(user_id, content_hash) WHERE status='pending'`；`confidence` CHECK 0–1。

### 5.15 `memory_never_mention` — 不要主动提起

`user_id`、`topic`、`topic_hash`、`source_entry_id`、`created_at`；唯一 `(user_id, topic_hash)`。

### 5.16 `memory_audit_logs` — 记忆审计

`user_id`、`action`、`target_type`、`target_id`、`details jsonb`、`created_at`。
只记录动作、ID、哈希/字段名，不记录完整敏感正文；追加写。

---

### 5.17 `memory_extraction_jobs` — 记忆候选提取任务（M1 修复新增）

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `id` | bigint | PK | |
| `user_id` | bigint | FK users, NOT NULL, CASCADE | |
| `user_message_id` | bigint | OneToOne ai_messages, NOT NULL, CASCADE | 同一消息只允许一个任务 |
| `status` | varchar(20) | NOT NULL, default 'pending' | pending/processing/succeeded/failed |
| `attempts` | smallint | NOT NULL, default 0 | 已领取次数 |
| `error_code` | varchar(50) | NOT NULL, default '' | 失败码 |
| `created_at` / `updated_at` | timestamptz | NOT NULL | updated_at 用于 processing 超时回收 |

索引：`(user_id, status)`、`(status, updated_at)`。
任务由独立 management command Worker 使用 `select_for_update(skip_locked=True)` 领取；
崩溃留下的 processing 任务超过 `MEMORY_EXTRACTION_STALE_MINUTES` 后转为 failed 并可重试。

### 5.18 M1 修复枚举 CHECK（0002 迁移）

- `memory_entries.category`：identity/study/goals/preference/people/constraint/stack/project
- `memory_entries.status`：active/archived/superseded/expired
- `memory_entries.source_type`：user_stated/system_record/ai_inferred/history/pending_verification
- `memory_settings.mode`：normal/readonly/off
- `ai_messages.role`：system/user/assistant
- `ai_messages.status`：pending/completed/failed
- `memory_extraction_jobs.status`：pending/processing/succeeded/failed

迁移文件：`ai.0002_message_ck_ai_messages_role_and_more`、`memory.0002_memoryextractionjob_and_more`。
**尚未执行 migrate**；若目标库已有数据，先检查非法枚举值，否则 CheckConstraint 会拒绝迁移。

### 5.19 `memory_dreaming_states` — Dreaming 游标（0003 新增）

`user_id` OneToOne users；`last_message_id` bigint NULL（最后一条完整处理的用户消息 id）；
`last_message_created_at` timestamptz NULL；`last_run_at` timestamptz NULL；`created_at/updated_at`。

- `Message.id` 是 `BigAutoField`，单调递增，`id > cursor` 可作为增量游标。
- 游标**只在整批消息成功后推进**；失败保持原值，重跑幂等。

### 5.20 `memory_dreaming_runs` — Dreaming 运行记录（0003 新增）

`user_id`、`status`（pending/running/succeeded/failed/partial）、`trigger`（manual/scheduled）、
`cursor_from`、`cursor_to`、`counts jsonb`、`error_code`、`started_at`、`finished_at`、`created_at/updated_at`。

- 部分唯一：`(user_id) WHERE status IN ('pending','running')`，保证每用户同一时刻只有一个有效运行。
- 索引：`(user_id, created_at)`、`(status, updated_at)`。

### 5.21 `memory_operations` — 幂等操作队列（0003 新增）

`user_id`、`operation_type`（add/update/archive/delete）、`target_entry_id`、`source_message_id`、
`payload jsonb`、`reason`、`idempotency_key`（UNIQUE）、`status`（pending/processing/succeeded/failed/skipped）、
`attempts`、`max_attempts`、`error_code`、`created_at/updated_at/completed_at`。

- 唯一幂等键由 `sha256(user, type, source_message_id, content_hash)` 生成。
- Worker 用 `select_for_update(skip_locked=True)` 领取；processing 超时回收为 pending。
- 执行必须经 `auto_write` / `write` 服务，不直接改 `memory_entries`。

### 5.22 `memory_vector_docs` — 向量同步 outbox（0003 新增）

`entry_id` OneToOne `memory_entries`（CASCADE）、`user_id`、`point_id`（uuid5 字符串）、
`content_hash`、`status`（pending/delete_pending/processing/synced/deleted/failed）、
`attempts`、`error_code`、`last_synced_at`、`created_at/updated_at`。

- 与记忆写入在**同一事务**写入；事务回滚则同步任务不产生。
- PostgreSQL 是事实源；Qdrant point 只是派生索引，检索命中后必须回查本表对应的 `memory_entries` 当前状态。
- 索引：`(user_id, status)`、`(status, updated_at)`、`(content_hash)`。

### 5.23 0003 迁移与回滚

迁移文件：`memory.0003_memorydreamingrun_memorydreamingstate_and_more`。

- 全部为新增字段（可空或带默认）与新增表，不删除、不改既有列语义。
- 回滚：按反向迁移删除新增表/列即可；不会影响现有 `memory_entries` 数据。
- `confidence` 默认 1.0，历史数据视为可信（人工/旧候选确认产生）。
- **本仓库未对开发库执行 migrate**。

## 6. 去重机制

| 场景 | 主键/唯一约束 | 说明 |
| --- | --- | --- |
| Android 通知 | `(source_id, external_id)` | external_id = 包名 + 通知 key/hash |
| 客户端重试 | `(user_id, client_message_id)` | 幂等键，重复返回原记录 |
| 平台消息 | `(source_id, external_id)` | 平台消息 ID 优先 |
| 无稳定 ID | `(user_id, dedup_hash)` 索引 + 服务层判重 | 内容 + 发送者 + 时间窗 |
| 任务创建 | `(user_id, client_request_id)` | 重试幂等 |
| 记忆 | `(user_id, content_hash) WHERE status=active` 部分唯一 | 规范化文本 SHA-256；近似内容由服务层判重 |

实现要求：

- 使用数据库唯一约束作为最终防线，不能只靠“先查再插”（并发下会重复）。
- 插入冲突时捕获并返回已有记录；不要吞掉其他完整性错误。
- `dedup_hash` 计算必须稳定：统一大小写、去首尾空白、合并连续空白；时间窗建议 1 分钟。
- 软删除记录不参与部分唯一索引，但同一 `client_message_id` 的幂等约束仍生效（不随删除释放）。

---

## 7. 软删除策略

| 表 | 软删除 | 说明 |
| --- | --- | --- |
| users | 是 | 注销后保留最小审计信息，30 天后清理 |
| external_messages | 是 | 用户删除消息 |
| tasks | 是 | 用户删除任务 |
| memory_entries | 是 | 归档/软删除；原话保留 |
| ai_conversations | 是 | 删除会话隐藏其消息 |
| platform_connections | 是 | 吊销连接，保留历史 |
| message_sources | 是 | 停用来源 |
| ai_messages | 否 | 随会话管理，不单独删除 |
| sync_records | 否 | 运维记录，按保留期清理 |
| ai_usage_logs | 否 | 计费记录，按保留期清理 |

规则：

- 查询默认过滤 `deleted_at IS NULL`，通过 `objects` 管理器统一实现。
- 唯一约束使用部分索引，避免软删除数据阻塞新建。
- 物理清理任务（P1）：软删除 30 天后清理；必须先确认没有外键依赖。
- 用户删除账号：停用 → 异步清理个人数据 → 保留不可识别的最小审计记录；具体合规要求待法务确认。

---

## 8. JSONB 使用原则

允许：

- 平台原始字段的白名单快照（`external_messages.metadata`）。
- 非敏感的适配器配置（`message_sources.config`）。
- AI 输出附加信息（`ai_messages.metadata`、`tasks.metadata`）。

禁止：

- 存放密码、Token、API Key、平台 Secret。
- 存放需要频繁过滤/排序/关联的核心字段（应建列）。
- 无上限增长的大对象（单字段建议 ≤ 16 KB）。
- 用 JSONB 替代清晰的关系模型。

规则：

- 写入前校验形状；只存白名单键。
- 查询使用 JSONB 操作符时必须有索引（GIN/表达式索引），否则 MVP 不查。
- 结构变化不需要 migration，但必须更新文档和校验逻辑。

---

## 9. 迁移规范

1. 使用 `python manage.py makemigrations`，不手写 SQL 迁移，除非有明确理由。
2. 提交前用 `sqlmigrate` 检查生成的 SQL，确认无意外锁表、无数据丢失。
3. 迁移文件与模型同 PR 提交；禁止只改模型不提交迁移。
4. 已应用的迁移禁止修改；修正用新迁移。
5. 迁移必须可在空库上从零执行成功。
6. 数据迁移与结构迁移分开；数据迁移必须幂等、可重复执行。
7. 大表变更：
   - 加列：先 nullable 或带默认值（PostgreSQL 11+ 常量默认值不重写表）。
   - 加索引：生产使用 `CREATE INDEX CONCURRENTLY`（需要单独迁移或手动执行，不能放在事务里）。
   - 删除列：先停止读写，再删除；分两个版本。
8. 迁移执行是部署步骤，不在应用启动时自动执行。
9. 生产迁移前必须备份；有回滚方案。
10. 迁移失败不得手工改 `django_migrations` 表“修复”。

---

## 10. 索引与性能

- 所有外键列建索引（Django 默认）。
- 列表查询按 `(user_id, 排序字段)` 建复合索引。
- 高频过滤条件（`status`、`ai_status`）使用部分索引，减小体积。
- 避免冗余索引；上线前用 `EXPLAIN ANALYZE` 验证关键查询。
- 消息列表必须分页；禁止无上限查询。
- 禁止 N+1：合理使用 `select_related` / `prefetch_related`。
- 慢查询日志阈值建议 500ms，定期检查。

---

## 11. 数据保留与备份

| 数据 | 保留策略（MVP 默认） |
| --- | --- |
| 消息、任务、记忆、会话 | 用户主动删除前保留 |
| AI 用量日志 | 180 天 |
| 同步记录 | 90 天 |
| 应用日志 | 30 天 |
| 软删除数据 | 30 天后物理清理（P1 任务） |

- 每日 `pg_dump` 全量备份，保留 7 天；生产建议开启 WAL 归档（P1）。
- 备份加密存储，访问受控。
- 每季度至少做一次恢复演练；未验证的备份不算备份。
- 备份不得包含在代码仓库或公开对象存储中。

---

## 12. 迁移到实现时的检查清单

- [ ] 自定义 User 在首次 migration 前确定。
- [ ] 所有表显式 `db_table`，与本文档一致。
- [ ] 所有 CHECK/唯一索引已实现，并在测试中覆盖。
- [ ] 所有用户表有 `user_id` 且查询强制隔离。
- [ ] 软删除默认管理器生效。
- [ ] JSONB 字段有写入校验和白名单。
- [ ] 空库 `migrate` 成功，测试库可重复创建。
- [ ] `sqlmigrate` 检查无破坏性操作。
- [ ] 文档与模型一致；不一致时先改文档或代码，不允许长期漂移。
