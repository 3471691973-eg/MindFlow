# 模块：长期记忆

> 状态：已测试（后端 Mock + 真实 PostgreSQL/Qdrant/BGE ONNX 联调；真实 DeepSeek 与生产部署未验证）
> 优先级：P0
> 最后更新：2026-12-11
> 相关：[API §12](../api/API_CONVENTIONS.md) · [数据库 §5.10–5.23](../database/DATABASE.md) · [AI 规范 §4.3](../ai/AI_GUIDELINES.md) · [部署运维](../development/MEMORY_DEPLOYMENT.md) · [ADR 0007](../decisions/0007-memory-automation-and-vector-recall.md) · [E2E 测试](../MEMORY_E2E_TEST_REPORT.md) · [性能](../MEMORY_PERFORMANCE_REPORT.md) · [验收](../MEMORY_E2E_ACCEPTANCE.md)

## 1. 模块目标

三层长期记忆：常驻 Profile、结构化条目、原始对话档案。在 M1 基础上补齐：

- 自动记忆（免确认写入）；
- 新旧关系识别与自动更新；
- Dreaming 增量整理；
- 幂等操作队列；
- 本地 Embedding + Qdrant 语义召回 + 混合检索；
- 完整用户控制（查看/修改/归档/逻辑删除/遗忘/模式/审计）。

PostgreSQL 是唯一事实源；向量索引可重建。

## 2. 架构

```mermaid
flowchart LR
  Msg[Message] --> Extract[提取 Worker]
  Extract --> Conf[confidence.py]
  Conf -->|高| Rel[relations.py]
  Conf -->|中| Cand[MemoryCandidate]
  Conf -->|低| Drop[丢弃]
  Rel --> Auto[auto_write.py]
  Auto --> Write[write.py 唯一写入口]
  Write --> Entry[MemoryEntry]
  Write --> Outbox[MemoryVectorDoc]
  Outbox --> Sync[vector/sync.py] --> Qdrant[(Qdrant)]
  Dream[Dreaming] --> Ops[MemoryOperation] --> Auto
  Entry --> Profile[MemoryProfile]
  Profile --> Context[对话上下文]
  Qdrant --> Retrieval[retrieval.py 混合检索] --> Context
```

## 3. 实现

### 3.1 模型（`apps/memory/models.py`）

- `MemoryEntry`：新增 `confidence`（0–1）；保留 8 分类、4 状态、keywords、importance、来源、evidence、expires、never_mention、superseded_by、conflict_group、deleted_at。
- `MemoryProfile` / `MemoryProfileSnapshot`：由有效条目派生，≤1200 字符，版本 + 快照。
- `MemorySettings`：`mode` + 可空的每用户覆盖（自动写入、阈值、Dreaming、Top-K、容量）。
- `MemoryCandidate`：新增 `confidence`、`basis`、`scope`；中等置信度/冲突/关系不明的落点。
- `MemoryNeverMention`、`MemoryAuditLog`、`MemoryExtractionJob`：沿用。
- 新增 `MemoryDreamingState`（游标）、`MemoryDreamingRun`（运行记录）、`MemoryOperation`（幂等队列）、`MemoryVectorDoc`（向量 outbox）。
- 迁移：`memory.0003_memorydreamingrun_memorydreamingstate_and_more`（全新增，可反向）。

### 3.2 自动记忆

- `services/candidates.py`：`extract_raw_candidates` 只调用一次 LLM，返回结构化候选；`extract_from_turn` 保留为“只生成候选”的旧路径。
- `services/confidence.py`：确定性评分。信号：第一/第三人称、显式记忆指令、长期/一次性、证据是否原文、分类、冲突。阈值默认 0.85 / 0.60，可被用户设置覆盖。
- `services/relations.py`：`add / supplement / update / conflict / pending / noop`。精确/近似重复判 noop；时间更新词判 update；补充词判 supplement；不确定进 pending。
- `services/auto_write.py`：`decide`（只读）与 `apply`（写入）。高置信度直接写入，中等进候选，低丢弃；更新时新条目写入后旧条目 `superseded`；补充时旧条目保留；冲突进候选。
- 所有写入复用 `write.create_entry`：敏感检测、精确/近似查重、容量、字段校验、归属校验、事务、审计、Profile 重建。重复不会让 Worker 失败。
- 敏感检测异常时 fail-closed：`refusal()` 抛异常视为拒绝自动写入。

### 3.3 Dreaming

- 游标：`Message.id` 为 `BigAutoField`，`id > cursor` 增量；同时保存 `created_at` 便于未来扩展。
- 每用户一个 `MemoryDreamingState`；`MemoryDreamingRun` 部分唯一约束保证同一用户只有一个 pending/running。
- 每批最多 `MEMORY_DREAMING_MAX_MESSAGES` 条消息；逐条调用提取；候选通过 `MemoryOperation` 幂等执行。
- 维护：过期条目置 `expired`；近重复（文本 Jaccard ≥ 0.90）按重要度/新旧保留一条，另一条 `superseded`。
- **游标只在整批成功后推进**；失败/崩溃保持原值，重跑幂等。
- 单用户失败不影响其他用户。

### 3.4 操作队列

`services/operations.py`：`enqueue_candidate` / `enqueue` / `claim_operation` / `execute_operation`。

- 幂等键：`sha256(user, type, source_message_id, content_hash)`，数据库 UNIQUE。
- `SELECT ... FOR UPDATE SKIP LOCKED` 领取；processing 超时回收；attempts 达到上限停止。
- 执行经 `auto_write` / `write`；archive/delete 也走 `write`。

### 3.5 向量检索

- Embedding：`services/vector/embeddings.py` 调用本地 OpenAI 兼容服务（BGE-small-zh-v1.5，512 维），**不发送到第三方**。
- Qdrant：`services/vector/qdrant.py`，Server/HTTP 模式；单 collection + `user_id` payload 过滤。
- 同步：`services/vector/sync.py` 读写 `memory_vector_docs`（outbox）。写入/更新/归档/逻辑删除在同一事务标记；Worker 执行 upsert/delete；失败重试。
- 重建/对账：`reconcile.py` 检测缺失/过期/应删文档并修复；`rebuild_user` 单用户重建。
- 检索：`retrieval.py` 关键词/bigram + 向量召回 + RRF；命中回查 PostgreSQL（当前用户、active、未过期、未删除、未 never_mention）；向量异常自动降级关键词。
- 默认 `MEMORY_VECTOR_ENABLED=false`；未部署 Qdrant/Embedding 时行为与 M1 一致。

### 3.6 上下文注入

- `ai/services/context.py`：Profile + Top-K（去重 Profile 已含条目）+ 近期对话；记忆字符预算 `MEMORY_CONTEXT_MAX_CHARS`。
- `ai/services/chat.py`：对话成功后才入队提取；提取/记忆失败不影响回答。

### 3.7 遗忘与控制

- `entry` 归档、`turn` 归档该轮派生记忆、`never_mention`、`allow_mention`、`disable` 保留。
- 新增 `DELETE /memory/entries/{id}/` 逻辑删除（`deleted_at`），与归档/永久删除区分。
- `purge_user_data` 扩展：清理 Profile/候选/审计/Dreaming/操作队列/向量 outbox，并 best-effort 删除 Qdrant points；即使 Qdrant 删除失败，PostgreSQL 已删除，向量命中因回查失败而不会被召回。

## 4. 后台 Worker

```bash
# 记忆提取（聊天后）
python manage.py process_memory_extraction_jobs --once
python manage.py process_memory_extraction_jobs --loop --limit 20 --sleep 5

# 幂等操作队列
python manage.py process_memory_operations --once
python manage.py process_memory_operations --loop --sleep 5

# Dreaming
python manage.py run_memory_dreaming --once                # 处理已排队运行
python manage.py run_memory_dreaming --once --enqueue      # 定时任务：先入队再处理
python manage.py run_memory_dreaming --loop --enqueue --sleep 300
python manage.py run_memory_dreaming --user-id 7           # 单用户同步执行

# 向量同步 / 对账
python manage.py sync_memory_vectors --once
python manage.py sync_memory_vectors --loop --limit 50 --sleep 10
python manage.py reconcile_memory_vectors --dry-run
python manage.py reconcile_memory_vectors --user-id 7 --rebuild
```

所有 Worker：幂等、并发安全（`SKIP LOCKED`）、超时回收、SIGINT/SIGTERM 退出、`close_old_connections()`、结构化计数日志。systemd 示例见 [部署运维](../development/MEMORY_DEPLOYMENT.md)。

## 5. 测试

新增测试文件：

- `tests/test_auto_memory.py`：自动写入/候选/丢弃、第三人称、推断、显式指令、敏感、重复、update/supplement/conflict、容量。
- `tests/test_dreaming.py`：增量游标、幂等、失败不推进、跨用户隔离、单活跃运行、Profile 重建。
- `tests/test_operations.py`：幂等键、执行一次、重试上限、超时回收、archive/delete。
- `tests/test_vector.py`：outbox、同步、更新覆盖、归档/删除清理、用户隔离、PG 回查、向量故障降级、对账、重建、purge。
- `tests/test_hybrid_retrieval.py`：向量补充关键词、关闭时纯关键词、Top-K、用户隔离。
- `tests/test_memory_extended_api.py`：Dreaming API、审计、搜索、逻辑删除、设置扩展、向量状态。
- `tests/test_confidence.py`：确定性评分的纯单元测试（不依赖数据库）。
- 既有 `tests/test_memory.py`、`test_extraction_worker.py`、`test_joint_flow.py`、`test_ai_chat.py` 已按新行为调整。

全部 LLM/Embedding/Qdrant 使用 Mock；不消耗真实额度。

实际（2026-12-11）：`pytest` **156 passed in 4.57s**（隔离测试库）。

**真实基础设施联调**（独立 `mindflow_e2e` 库、Qdrant 1.20.3、BGE ONNX 量化模型）：
场景 A–I 全部通过；Qdrant 重启后 12/12 point 保留；Qdrant/Embedding 宕机时关键词回退；
并发更新与同步检测为 `stale`；Dreaming 重跑幂等。详见 [E2E 测试报告](../MEMORY_E2E_TEST_REPORT.md)。

## 6. 已知问题

- **真实 Qdrant 1.20.3、本地 BGE ONNX、真实 DeepSeek 均已验证**（Windows 开发机；30 次真实模型调用 / 22,208 tokens）。
- `MEMORY_VECTOR_ENABLED` 默认关闭；未部署 Qdrant/Embedding 时走关键词。
- 开发库尚未执行 `memory.0003` 迁移；真实联调使用独立 `mindflow_e2e` 库。
- 向量同步是最终一致：写入后到 Worker 执行前，语义召回可能短暂缺失（关键词仍可用，且不会召回错误数据）。
- Dreaming 每条消息一次 LLM 调用，消息量大时成本较高；受 `MEMORY_DREAMING_MAX_MESSAGES` 限制。
- 近重复合并阈值 0.90 偏保守，仍可能漏合并；不自动删除有冲突的历史事实。
- 量化 BGE 的相似度区间较窄（相关 ≈0.59、无关 ≈0.53），未设向量分数阈值；依赖 RRF + PG 回查。
- 真实模型已验证假设（丢弃）、否定（保存）、纠正（更新）、重复（noop）、第三人称（pending）；反讽/引用与复合事实部分更新仍未覆盖。
- Android 记忆页已接 `entries/` 列表、新增与删除接口，使用后端 8 类 category 与 4 种 status 展示；**尚未与真实后端联调**。
- 生产 4 核/4GB 尚未部署；容量规划见 [性能报告](../MEMORY_PERFORMANCE_REPORT.md) 与 [部署文档](../development/MEMORY_DEPLOYMENT.md)。
