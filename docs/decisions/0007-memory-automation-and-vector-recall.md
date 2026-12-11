# ADR 0007: 长期记忆自动化、Dreaming 与向量召回

- 状态：已确定（实现中；真实 Qdrant / ONNX 未验证）
- 日期：2026-12-11
- 决策者：后端架构

## 背景

M1 的记忆体系要求每条候选都由用户确认，达不到"正常聊天自动积累长期记忆"的产品目标。
同时，M1 只有 PostgreSQL 关键词检索，无法做语义召回。Hermes Custom 提供了可借鉴的
单用户文件/进程方案，但不能直接用于 Django 多用户 Web。

## 决策

1. **自动写入**：服务端根据可验证信号计算确定性 `confidence`，不信任模型自报概率。
   高置信度直接写入，中置信度进入 `MemoryCandidate`，低置信度丢弃。所有写入仍走
   `write.py` 的统一校验链。
2. **关系判定**：新增 `relations.py`，支持 add/supplement/update/conflict/pending/noop；
   只有明确的新旧替代才 `supersede`，不确定一律进候选。
3. **Dreaming**：新增游标 + 运行记录 + 幂等操作队列，使用 PostgreSQL 行锁和
   `SKIP LOCKED`，不引入 Celery。
4. **向量召回**：`qdrant-client`（Server/HTTP 模式）+ 本地 BGE-small-zh-v1.5 ONNX
   Embedding。PostgreSQL 是唯一事实源；向量命中必须回查 PostgreSQL；向量不可用时
   降级关键词检索。默认关闭 `MEMORY_VECTOR_ENABLED`。
5. **不采用 mem0 作为主框架**：MindFlow 已有自己的提取、敏感、写入、审计链路；
   mem0 的自动抽取会造成第二套事实源。可参考其配置经验（召回阈值、只抽取用户消息、
   provenance），但不引入其写入路径。

## 理由

- 多用户 Web 下，文件锁/JSONL/本地 Qdrant 文件模式不可用。
- LLM 输出不可信；确定性评分可测试、可解释、可调。
- PostgreSQL 事务 + 唯一约束 + outbox 能提供幂等与可恢复性，成本低于引入 Celery/Redis 队列。
- 本地 Embedding 避免把用户隐私正文发往第三方。

## 后果

- 新增 4 张表、4 个 Worker、若干 API；迁移 0003。
- 需要额外部署 Qdrant 与 Embedding 服务（可选，默认关闭）。
- Dreaming 每条消息一次 LLM 调用，成本随消息量线性增长，需要批次上限。
- 向量同步是最终一致；在 Worker 执行前语义召回可能短暂缺失，但不会召回错误数据。

## 备选方案

- **mem0 + Qdrant**：一体化但重复抽取、软删/复活行为难与 PG 对齐；依赖更重。
- **pgvector**：少一个 Qdrant 进程，但仍需 Embedding 服务，且需要安装扩展；留作后续可替换适配器。
- **Celery + Redis 队列**：现有 DB Job 模式已满足需求，引入新基础设施收益不足。

## 复审条件

- 记忆量级超过单机 Qdrant 承载，或需要多实例共享索引。
- Embedding 服务在 4 核/4GB 上不可接受。
- 自动写入的误写入率（通过审计抽样）超过可接受阈值。
