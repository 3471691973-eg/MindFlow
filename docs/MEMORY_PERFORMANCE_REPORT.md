# 长期记忆体系 — 性能与资源报告

> 日期：2026-12-11
> 重要说明：本次测量在**开发机**（24 逻辑核 / 64GB RAM）完成，**不是**目标 4 核 / 4GB 服务器。
> 下表是实测值；4GB 部分是依据实测 RSS 的容量规划，不是实测。

## 1. 测试环境

| 项 | 实测 |
| --- | --- |
| 逻辑 CPU | 24 |
| 总内存 | 64898 MB（约 63GB） |
| 空闲内存 | 43954 MB（约 43GB） |
| 磁盘可用 | 265 GB |
| PostgreSQL | 16.16 |
| Qdrant | 1.20.3 |
| Embedding | BGE-small-zh-v1.5 量化 ONNX，512 维 |
| Django | 5.2.20 / Python 3.11.9 |

## 2. 延迟实测

样本：20 次写入、20 次单条 Embedding、30 次混合检索、30 次关键词检索、20 次 Profile 读取。

| 操作 | p50 | p95 | 最大 |
| --- | --- | --- | --- |
| 记忆写入（含 Profile 重建 + outbox） | **8.58ms** | 9.95ms | 9.95ms |
| 单条 Embedding（HTTP） | **15.43ms** | 38.95ms | 38.95ms |
| Embedding batch 8 | 24.43ms | — | — |
| Embedding batch 32 | 39.57ms | — | — |
| 混合检索（关键词 + 向量 + RRF + PG 回查） | **44.62ms** | 50.68ms | 59.41ms |
| 关键词检索（关闭向量） | **2.08ms** | 2.62ms | 3.09ms |
| Profile 读取/校验 | **1.69ms** | 2.24ms | 2.24ms |
| 向量同步 11 条（含首次建 collection） | 2150ms（约 195ms/条，首条含建表） | — | — |
| Dreaming 25 条消息（假 LLM，无网络） | 422ms | — | — |

**结论**：

- 记忆写入与 Profile 读取是毫秒级，不构成瓶颈。
- 混合检索主要成本是 **Embedding 推理（约 15ms）+ Qdrant HTTP（约 10–20ms）**；p95 约 51ms，聊天可接受。
- 关闭向量时检索约 2ms，降级路径很快。
- 真实 LLM 网络延迟远大于以上所有本地操作；真实 DeepSeek 未测。

## 3. 内存实测（进程 RSS）

| 进程 | RSS |
| --- | --- |
| Qdrant Server | **125.3 MB** |
| Embedding（量化 23MB 模型） | **131.8 MB**（预热后；128.7MB 初次） |
| Embedding（全精度 91MB 模型） | **223.6 MB** |
| Django runserver（单进程） | **67.4 MB** |
| Operations Worker（`--loop` 空闲） | **58.1 MB** |
| PostgreSQL（全部子进程合计） | **100.1 MB** |
| Dreaming 进程（25 条，假 LLM） | 61.1 MB 峰值 |

量化模型比全精度省约 **95MB**，延迟 14.2ms vs 17.9ms，本次样本语义分数不劣于全精度 → **推荐量化版**。

## 4. 4 核 / 4GB 容量规划

常驻组合（推荐：Worker 用 timer `--once`，不常驻 loop）：

| 组件 | 预算 |
| --- | --- |
| OS + 基础服务 | 300–400MB |
| PostgreSQL（shared_buffers 256MB） | 180–280MB |
| Django（gunicorn 2 worker） | 140–200MB |
| Qdrant（单 collection） | 130–180MB |
| Embedding（量化，单进程） | 135–160MB |
| 一个短时 Worker（timer 触发） | 50–80MB |
| **合计** | **约 0.95–1.3GB** |

4GB 机器有约 2.7GB 余量，可承受页面缓存、突发批量和系统波动。

### 建议默认值

```env
MEMORY_VECTOR_ENABLED=true
MEMORY_EMBEDDING_DIMS=512
MEMORY_VECTOR_SYNC_BATCH_SIZE=50
MEMORY_OPERATION_BATCH_SIZE=20
MEMORY_DREAMING_MAX_MESSAGES=25
MEMORY_DREAMING_BATCH_USERS=20
MEMORY_VECTOR_FAILURE_COOLDOWN_SECONDS=60
```

- `OMP_NUM_THREADS=2`（Embedding 服务），避免占满 4 核。
- Qdrant 容器/服务内存上限 512MB。
- gunicorn 2 worker（`--workers 2 --threads 2` 或等价）。
- 不要同时常驻 4 个 `--loop` Worker；用 systemd timer 每分钟 `--once`。
- Dreaming 每天一次，批次 25；如消息量大，分多批或降低批次。
- 向量同步批次 50；首次全量重建可能持续数分钟，属预期。

## 5. 瓶颈与优化

| 瓶颈 | 现状 | 优化优先级 |
| --- | --- | --- |
| 真实 LLM 调用 | 每轮提取 1 次；Dreaming 每条消息 1 次 | 控制 Dreaming 批次；提取已异步 |
| Embedding | 15ms/条，批量摊薄 | 批量写同步；单进程限制线程 |
| Qdrant HTTP | ~10–20ms/次 | 本地回环；单 collection |
| 混合检索 | p95 51ms | 可接受；必要时降低候选数 |
| Worker 内存 | 50–80MB/个 | 用 timer，避免常驻多个 |
| 向量 outbox 堆积 | Qdrant 故障时保留 pending | 恢复后批量同步；监控计数 |

## 6. 稳定性观察

- 30 次混合检索 + 20 次嵌入 + 20 次写入连续执行，无异常、无内存增长迹象。
- Qdrant 重启后 12 个 point 完整保留。
- 故障注入下检索稳定降级，无异常泄漏到聊天。
- **未执行长时间 soak 测试（小时级）**；未在 4GB 机器上实测。上述为短时实测 + 容量规划。

## 7. 真实 DeepSeek 成本与延迟

实测（`deepseek-flash`，短文本）：

| 项 | 实测 |
| --- | --- |
| 单次提取延迟 | 约 1.5s（网络为主） |
| 单次示例 tokens | prompt 667 + completion 60 = 727 |
| 10 轮自动记忆 | 10 次 / **7,627 tokens** |
| 20 条 Dreaming | 20 次 / **14,581 tokens** |
| 合计（一次完整联调） | 30 次 / **22,208 tokens** |

- 记忆提取：每条用户消息 1 次 LLM 调用（异步，不阻塞聊天）。
- Dreaming：每条待整理消息 1 次 LLM 调用（默认每天一次、最多 25 条/用户）。
- Embedding：本地推理，无 API 费用。
- 真实成本按供应商账单结算；本地日志只记录 tokens，不记录正文。
