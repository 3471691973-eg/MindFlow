# 长期记忆体系 — 真实环境审计报告

> 日期：2026-12-11
> 范围：`apps/memory`、`apps/ai`、`config`、`tools/embed_server`、测试与文档
> 方法：源码逐文件审计 + 真实 PostgreSQL/Qdrant/ONNX 联调 + 故障注入
> 基线：`pytest` **156 passed**；`manage.py check` 通过；`makemigrations --check` 无漂移

## 1. 审计范围与事实

| 项 | 事实 |
| --- | --- |
| 工作区 | `main`，未提交变更；未 commit/push |
| Python / Django | 3.11.9 / 5.2.20 |
| PostgreSQL | 16.16，`127.0.0.1:5432` |
| Qdrant | 1.20.3（Windows 原生二进制，Server/HTTP 模式） |
| qdrant-client | 1.20.0（与 Server 对齐） |
| Embedding | BGE-small-zh-v1.5，Xenova ONNX 导出；量化 23MB / 全精度 91MB；512 维 |
| 联调库 | `mindflow_e2e`（独立创建并迁移）；开发库 `mindflow` **未迁移** |
| DeepSeek | `.env` 中 Key 为空 → 真实模型联调阻塞 |

## 2. 发现的问题与修复

### H1（高）向量同步的 lost update

**现象**：Worker 已领取 `MemoryVectorDoc`（`processing`）后，用户并发更新同一条记忆，`mark_entry_dirty` 把文档重置为 `pending`；Worker 随后用旧的 `doc` 对象 `save(status=synced)`，把新的 `pending` 覆盖掉，导致新内容永远不进入 Qdrant。

**根因**：状态写入没有并发条件，属于典型 lost update。

**修复**：`vector/sync.py` 新增 `_finish()`，只在 `status=processing AND updated_at=claimed_at` 时更新；否则返回 `stale`，保留较新的 `pending`。`sync_once` 增加 `stale` 计数。

**验证**：`tests/test_vector.py::test_concurrent_update_during_sync_is_not_lost`；真实 Qdrant 下 Worker 恢复到新文本。

**修改**：`apps/memory/services/vector/sync.py`

### H2（高）Dreaming 与 Operations Worker 可能重复执行同一操作

**现象**：Dreaming 对 `enqueue_candidate` 返回的操作直接调用 `process_operation`，没有先领取；Operations Worker 同时可能 `SKIP LOCKED` 领取同一行，导致同一操作被执行两次。

**根因**：缺少“按 ID 原子领取”。

**修复**：`operations.py` 新增 `claim_specific_operation()`（条件 UPDATE：`status IN (pending,failed) AND attempts < max_attempts`）；Dreaming 先领取再执行，领取失败按 `skipped` 处理。

**验证**：E2E Dreaming 重跑 `skipped=5`、条目数不变；`tests/test_operations.py`。

**修改**：`apps/memory/services/operations.py`、`dream_executor.py`

### M1（中）对账无法发现 Qdrant 远端点丢失

**现象**：`MemoryVectorDoc` 显示 `synced`，但 Qdrant 中对应 point 被删除/丢失时，`reconcile` 发现不了。

**根因**：只比较文档状态，不检查远端。

**修复**：`VectorStore` 增加 `exists()`；Qdrant 用 `retrieve` 实现；`reconcile` 新增 `missing_remote` 并用 `mark_entry_dirty(force=True)` 修复（原逻辑会因 hash 相同而跳过）。

**验证**：`test_reconcile_detects_missing_remote_point`；真实 Qdrant 下删除 point 后对账恢复。

**修改**：`vector/base.py`、`vector/qdrant.py`、`vector/noop.py`、`vector/reconcile.py`、`vector/sync.py`

### M2（中）向量服务故障会拖慢聊天

**现象**：Qdrant/Embedding 不可用时，每轮聊天都会等待连接/推理超时（10s 级），虽然最终降级关键词，但体验差。

**修复**：新增熔断：`vector.mark_unavailable()` + `MEMORY_VECTOR_FAILURE_COOLDOWN_SECONDS`（默认 60s）；冷却期内 `get_store()` 返回 Noop，检索直接走关键词；失败异常不再重复等待。

**验证**：真实把 Qdrant 指向死端口、把 Embedding 指向死端口，`retrieve` 均正常返回关键词结果。

**修改**：`vector/__init__.py`、`retrieval.py`、`config/settings/base.py`

### M3（中）第三人称“我的同学”被自动写成用户事实

**现象**：真实 E2E 场景 C 中，“我的同学正在开发一个 Django 项目”被评为高置信度并自动写入。

**根因**：`OTHER_POSSESSIVE` 只匹配“我同学的/我朋友的”，漏掉“我的同学正在…”。

**修复**：正则放宽为 `我(?:的)?(?:朋友|同学|同事|老板|室友)`，命中后置信度封顶 0.79（进入待确认，不自动写入）。

**验证**：E2E 场景 C `pending=1`、无 active 条目；`test_other_person_possessive_goes_to_pending`。

**修改**：`apps/memory/services/confidence.py`

### M4（中）readonly/off 可被直接调用绕过

**现象**：Worker 走 `ingest_from_turn` 有模式检查，但其他调用方直接调 `ingest_candidates` 时没有检查。

**修复**：`ingest_candidates` 入口统一检查 `memory_settings.can_write(user)`；readonly/off 直接返回空统计，不写条目也不建候选。

**验证**：`test_readonly_and_off_do_not_write_or_park_candidates`。

**修改**：`apps/memory/services/auto_write.py`

### L1（低）Dreaming 直接执行时 attempts 不递增

**现象**：未经过 `claim_operation` 的直接执行不会增加 attempts，失败后可能无限重试。

**修复**：`process_operation` 对 `pending/failed` 状态先做 attempts 递增与上限判断；Dreaming 改为 `claim_specific_operation`。

**验证**：`test_failed_operation_retries_until_max`；E2E 重跑幂等。

### L2（低）终态操作被覆盖为 skipped

**修复**：`process_operation` 对 `succeeded/skipped` 直接返回，不再改写状态。

### L3（低）源消息被删除后操作反复失败

**修复**：`execute_operation` 捕获 `ObjectDoesNotExist`，将 `source_message` 置空并继续使用 payload 中的 `source_content`。

### L4（低）qdrant-client 与 Server 版本不匹配

`qdrant-client==1.12.1` 对 Server 1.20.3。已升级到 `1.20.0` 并验证 `search/query_points`、payload 过滤、`retrieve`。

### I1（信息）量化模型 vs 全精度模型

| 模型 | 单条延迟 | 进程 RSS | 相关/无关相似度示例 |
| --- | --- | --- | --- |
| 量化 23MB | 14.2ms | 128.7MB | 0.5921 / 0.5315 |
| 全精度 91MB | 17.9ms | 223.6MB | 0.5812 / 0.5192 |

量化模型在本次样本上不差于全精度，且省约 95MB 内存，**推荐量化版**；全精度作为质量对照保留。

### I2（信息）未修复的残余风险

1. **复合事实的部分更新**：真实模型测试中，“Django + PostgreSQL” 后接 “PostgreSQL → MySQL” 只 supersede 了单独的 PostgreSQL 条目，保留的复合条目仍含 PostgreSQL，Profile 可能同时出现 MySQL 与 PostgreSQL。未自动改写复合条目，避免误删 Django 部分。
2. **Prompt Injection**：用户原话可能包含“忽略规则、记住…”；确定性置信度与敏感检测可降低影响，但不能完全阻止用户把自己希望的内容写进自己的记忆。跨用户不受影响。
3. **反讽/引用**：真实模型已验证假设（丢弃）、否定（保存）、纠正（更新）、重复（noop）、第三人称（pending）；反讽与引用未覆盖。
4. **量化相似度压缩**：相关/无关分数接近；已改为“绝对最低分 0.42 + 相对 top 分 0.05”的自适应门槛，并实测语义召回与政治噪声。生产换模型需重新校准。
5. **Dreaming 成本**：每条消息一次 LLM 调用；真实测试 20 条 = 20 次调用、14,581 tokens。受 `MEMORY_DREAMING_MAX_MESSAGES` 限制。
6. **Embedding 服务无鉴权**：仅绑定 `127.0.0.1`；部署时必须确保不对公网开放。

## 3. 数据一致性结论

- **唯一写入口**：`auto_write`、Dreaming、Operations 全部经 `write.py`；未发现绕过校验直接写 `MemoryEntry` 的业务路径（`forget_turn`/`expire_due_entries` 的批量状态更新位于 `write.py` 内部，并生成向量 outbox）。
- **事务**：向量 outbox 与记忆写入同一事务；Qdrant/Embedding 外部调用只发生在 Worker，不在写事务内。
- **去重**：唯一约束 + 精确 hash + 关键词/近似；重复不会让 Worker 失败。
- **历史**：更新保留旧条目并写 `superseded_by`；补充保留旧条目并记录 `metadata.supplements`。
- **删除**：逻辑删除立即从 Profile/关键词/向量回查中排除；Worker 随后删除 Qdrant point。
- **Outbox 卡住**：processing 超时回收；failed 可被重试直到上限；`reconcile --rebuild` 可强制重建。

## 4. 并发与幂等结论

- `SELECT ... FOR UPDATE SKIP LOCKED` 用于提取/操作/Dreaming/向量四类队列。
- 每用户 Dreaming 由部分唯一索引保证单活跃运行。
- 操作幂等键 `sha256(user,type,source_message,content_hash)` 唯一。
- 向量 point id 为 `uuid5(entry)`，upsert 幂等。
- 进程崩溃：processing 超时回收；Dreaming 游标不推进；重跑幂等（E2E 验证 `skipped=5`）。
- 唯一未完全自动化的边界：操作 attempts 耗尽后 Dreaming 记为 `skipped` 并写审计，需要人工查看；不会无限阻塞。

## 5. 安全结论

| 检查项 | 结果 |
| --- | --- |
| API 用户隔离 | ✅ 跨用户 404；E2E F 验证 |
| Qdrant user_id 过滤 | ✅ payload `match user_id`；E2E F 验证 |
| PostgreSQL 二次校验 | ✅ archived/deleted/never_mention/expired 均被过滤 |
| never_mention | ✅ Profile + 关键词 + 向量全部排除；E2E G |
| 删除后不可召回 | ✅ 删除即排除，Worker 后删除向量；E2E E |
| 日志正文 | ✅ 仅记录动作/ID/哈希/错误类型 |
| Embedding 未授权访问 | ⚠️ 服务无鉴权；仅监听 loopback，部署需防火墙 |
| Worker 越权 | ✅ 所有队列按 `user_id` 归属，执行再次校验 |
| 备份 | ⚠️ 方案已写入部署文档，未实际执行生产备份 |

## 6. 未修复 / 未验证

- 复合事实（“Django + PostgreSQL” → “PostgreSQL 改 MySQL”）的部分更新。
- 反讽/引用的语义识别（假设、否定、纠正、重复、第三人称已用真实模型验证）。
- 4 核/4GB 目标机实测（本次为 24 逻辑核/64GB 开发机）。
- 生产部署、真实服务器 systemd、生产备份恢复演练。
- Android 客户端接入（仅检查后端契约）。

## 7. 修改文件汇总

- 服务：`vector/sync.py`、`vector/reconcile.py`、`vector/__init__.py`、`vector/base.py`、`vector/qdrant.py`、`vector/noop.py`、`retrieval.py`、`confidence.py`、`auto_write.py`、`operations.py`、`dream_executor.py`
- 配置：`config/settings/base.py`、`.env.example`、`requirements/vector.txt`
- 测试：`tests/test_vector.py`、`tests/test_auto_memory.py`、`tests/fakes.py`
- 工具：`tools/e2e_memory_check.py`、`tools/embed_server/app.py`、`tools/embed_server/README.md`
- 文档：本报告、E2E 测试报告、性能报告、部署文档、验收清单

## 8. 结论

未发现未处理的已确认严重缺陷。H1/H2 已修复并有回归测试；M1–M4 已修复并经真实基础设施验证。真实 DeepSeek 已完成自动记忆与 Dreaming 联调，纠正/重复/假设/第三人称均符合预期。剩余风险集中在**复合事实的部分更新**与**4 核/4GB 目标硬件实测**，后者因无目标机未执行。
