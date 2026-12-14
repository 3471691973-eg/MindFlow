# 记忆体系部署与运维

> 状态：Windows 开发机已完成真实联调；**生产 4 核/4GB 服务器尚未部署**
> 最后更新：2026-12-11
> 说明：本文的 Windows 仅指**开发机**；DWS 可在 Windows 上研究，但最终消息采集运行环境是 Android 手机。
> 相关：[记忆模块](../modules/memory.md) · [E2E 测试报告](../MEMORY_E2E_TEST_REPORT.md) · [性能报告](../MEMORY_PERFORMANCE_REPORT.md) · [Embedding 服务](../../backend/tools/embed_server/README.md)

## 1. 版本与实测基线

| 组件 | 已验证版本/配置 |
| --- | --- |
| Python | 3.11.9 |
| Django | 5.2.20 |
| PostgreSQL | 16.16 |
| Qdrant Server | **1.20.3**（HTTP 6333 / gRPC 6334，Server 模式） |
| qdrant-client | **1.20.0**（`requirements/vector.txt`） |
| Embedding 模型 | BGE-small-zh-v1.5 ONNX，512 维，CLS + L2 |
| 量化模型 | 23MB，单条约 14ms，RSS ≈ 132MB |
| 全精度模型 | 91MB，单条约 18ms，RSS ≈ 224MB |

实测（开发机 24 核/64GB，非目标机）：

- Qdrant RSS 125MB；Embedding 量化 132MB；Django 单进程 67MB；Worker 58MB；PostgreSQL 合计 100MB。
- 记忆写入 p50 8.6ms；混合检索 p50 45ms / p95 51ms；关键词检索 p50 2ms。
- Qdrant 重启后 point 完整保留（12/12）。

## 2. 组件与 4 核/4GB 容量规划

| 组件 | 预算 |
| --- | --- |
| OS + 基础服务 | 300–400MB |
| PostgreSQL（shared_buffers 256MB） | 180–280MB |
| Django（gunicorn 2 worker） | 140–200MB |
| Qdrant（单 collection） | 130–180MB |
| Embedding（量化，单进程） | 135–160MB |
| 短时 Worker（timer 触发） | 50–80MB |
| **合计** | **约 0.95–1.3GB** |

建议：**不要常驻 4 个 `--loop` Worker**；用 systemd timer 每分钟 `--once`。Dreaming 每天一次。

## 3. 环境变量

见 `backend/.env.example`。最小可用：

```env
MEMORY_AUTO_WRITE_ENABLED=true
MEMORY_DREAMING_ENABLED=true
MEMORY_VECTOR_ENABLED=true

MEMORY_QDRANT_URL=http://127.0.0.1:6333
MEMORY_QDRANT_API_KEY=
MEMORY_QDRANT_COLLECTION=mindflow_memory

MEMORY_EMBEDDING_URL=http://127.0.0.1:8123/v1
MEMORY_EMBEDDING_MODEL=bge-small-zh-v1.5
MEMORY_EMBEDDING_DIMS=512
MEMORY_EMBEDDING_TIMEOUT=10
MEMORY_EMBEDDING_BATCH_SIZE=16

MEMORY_OPERATION_MAX_ATTEMPTS=3
MEMORY_DREAMING_MAX_MESSAGES=25
MEMORY_VECTOR_FAILURE_COOLDOWN_SECONDS=60
```

`MEMORY_VECTOR_ENABLED=false` 时完全走 PostgreSQL，行为与 M1 一致。

## 4. 依赖安装

```bash
cd /srv/mindflow/backend
.venv/bin/pip install -r requirements/base.txt
# 仅启用向量检索时：
.venv/bin/pip install -r requirements/vector.txt
```

`qdrant-client` 为可选依赖，未安装时自动使用 Noop 适配器。

## 5. Qdrant Server 1.20.3

不要使用本地文件模式（单进程独占锁，不适用多 Worker）。

### 5.1 Docker（Linux 推荐）

```bash
docker run -d --name mindflow-qdrant \
  -p 127.0.0.1:6333:6333 -p 127.0.0.1:6334:6334 \
  -v /srv/mindflow/qdrant:/qdrant/storage \
  --memory=512m \
  qdrant/qdrant:v1.20.3
```

### 5.2 原生二进制（Windows 开发机已验证）

```powershell
# 下载 qdrant-x86_64-pc-windows-msvc.zip（v1.20.3）
$env:QDRANT__STORAGE__STORAGE_PATH="C:/Users/<user>/.mindflow-tools/qdrant/storage"
$env:QDRANT__SERVICE__HTTP_PORT="6333"
$env:QDRANT__SERVICE__GRPC_PORT="6334"
$env:QDRANT__TELEMETRY_DISABLED="true"
.\qdrant.exe
```

- 只监听 `127.0.0.1`，不要暴露公网。
- collection 由应用首次同步自动创建（Cosine，512 维），并自动建 `user_id` payload 索引。
- 验证：`curl http://127.0.0.1:6333/collections`。

## 6. Embedding 服务（BGE-small-zh-v1.5 ONNX）

### 6.1 模型文件

来源：Hugging Face 镜像 `Xenova/bge-small-zh-v1.5`（`BAAI/bge-small-zh-v1.5` 的 ONNX 导出）。

| 文件 | 大小 | SHA-256 |
| --- | --- | --- |
| `model_quantized.onnx`（复制为 `model.onnx`） | 23MB | `15b717c382bcb518ba457b93ea6850ede7f4f1cd8937454aa06972366cd19bcc` |
| `model.onnx`（全精度） | 91MB | `69a0b846f4f116b5e6aabf9546ea6754d02264f3211a13a1bd69b31b8040749a` |
| `tokenizer.json` | 429KB | `48cea5d44424912a6fd1ea647bf4fe50b55ab8b1e5879c3275f80e339e8fae26` |
| `config.json` | 716B | `d4193ead3a810fd694fa8a31d7fc72fbaebc0668b603e398734bf2f6538ff42f` |

下载：

```bash
mkdir -p backend/tools/embed_server/models/bge-small-zh-v1.5
cd backend/tools/embed_server/models/bge-small-zh-v1.5
curl -L -o model.onnx \
  https://hf-mirror.com/Xenova/bge-small-zh-v1.5/resolve/main/onnx/model_quantized.onnx
curl -L -o tokenizer.json \
  https://hf-mirror.com/Xenova/bge-small-zh-v1.5/resolve/main/tokenizer.json
curl -L -o config.json \
  https://hf-mirror.com/Xenova/bge-small-zh-v1.5/resolve/main/config.json
sha256sum model.onnx tokenizer.json config.json   # 与上表核对
```

模型文件已被 `.gitignore` 忽略，不得提交。

### 6.2 启动

```bash
cd backend/tools/embed_server
python -m venv .venv
.venv/bin/pip install -r requirements.txt

EMBED_MODEL_DIR=./models/bge-small-zh-v1.5 \
OMP_NUM_THREADS=2 \
.venv/bin/uvicorn app:app --host 127.0.0.1 --port 8123
```

健康检查：

```bash
curl http://127.0.0.1:8123/health
# {"status":"ok","model":"bge-small-zh-v1.5","dims":512}
```

单条验证（UTF-8）：

```bash
python - <<'PY'
import json,urllib.request
req=urllib.request.Request("http://127.0.0.1:8123/v1/embeddings",
  data=json.dumps({"model":"bge-small-zh-v1.5","input":["用户喜欢喝咖啡"]},ensure_ascii=False).encode(),
  headers={"Content-Type":"application/json"},method="POST")
print(len(urllib.request.urlopen(req).read()))
PY
```

### 6.3 systemd 示例

```ini
[Unit]
Description=MindFlow embedding service
After=network.target

[Service]
WorkingDirectory=/srv/mindflow/backend/tools/embed_server
Environment=EMBED_MODEL_DIR=/srv/mindflow/models/bge-small-zh-v1.5
Environment=OMP_NUM_THREADS=2
ExecStart=/srv/mindflow/backend/tools/embed_server/.venv/bin/uvicorn app:app --host 127.0.0.1 --port 8123
Restart=always
MemoryMax=700M
KillSignal=SIGTERM

[Install]
WantedBy=multi-user.target
```

服务无鉴权，**必须**只绑定 loopback 并由防火墙阻断外部访问。

## 7. Worker（systemd timer）

统一：`WorkingDirectory=/srv/mindflow/backend`，`EnvironmentFile=/srv/mindflow/backend/.env`，解释器 `/srv/mindflow/backend/.venv/bin/python`。

| 服务 | ExecStart | 建议频率 |
| --- | --- | --- |
| `mindflow-extraction.service` | `manage.py process_memory_extraction_jobs --once` | 每分钟 |
| `mindflow-operations.service` | `manage.py process_memory_operations --once` | 每分钟 |
| `mindflow-vectors.service` | `manage.py sync_memory_vectors --once` | 每分钟 |
| `mindflow-dreaming.service` | `manage.py run_memory_dreaming --once --enqueue` | 每天 03:30 |

示例：

```ini
# /etc/systemd/system/mindflow-vectors.service
[Unit]
Description=MindFlow vector sync
After=network.target postgresql.service

[Service]
Type=oneshot
WorkingDirectory=/srv/mindflow/backend
EnvironmentFile=/srv/mindflow/backend/.env
ExecStart=/srv/mindflow/backend/.venv/bin/python manage.py sync_memory_vectors --once
```

```ini
# /etc/systemd/system/mindflow-vectors.timer
[Unit]
Description=Run MindFlow vector sync every minute

[Timer]
OnBootSec=60
OnUnitActiveSec=60

[Install]
WantedBy=timers.target
```

启用：

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now mindflow-extraction.timer mindflow-operations.timer \
  mindflow-vectors.timer mindflow-dreaming.timer
```

停止/重启/状态：

```bash
sudo systemctl stop mindflow-vectors.timer
sudo systemctl restart mindflow-vectors.service
systemctl list-timers 'mindflow-*'
journalctl -u mindflow-vectors.service -n 100 --no-pager
```

## 8. 数据库迁移

```bash
cd /srv/mindflow/backend
.venv/bin/python manage.py migrate
```

- 0003 全为新增表/字段，可反向。
- **本仓库未对开发库执行迁移**；联调使用独立 `mindflow_e2e`。
- 迁移前备份。

## 9. 备份与恢复

```bash
# PostgreSQL
pg_dump -Fc mindflow > /backup/mindflow-$(date +%F).dump
# Qdrant 快照
curl -X POST http://127.0.0.1:6333/collections/mindflow_memory/snapshots
# 模型
tar czf /backup/bge-small-zh-v1.5.tar.gz /srv/mindflow/models/bge-small-zh-v1.5
```

恢复/重建索引：

```bash
python manage.py reconcile_memory_vectors --user-id <id> --rebuild
python manage.py reconcile_memory_vectors --dry-run
python manage.py reconcile_memory_vectors
```

## 10. 健康检查与监控

```bash
curl http://127.0.0.1:6333/collections/mindflow_memory
curl http://127.0.0.1:8123/health
curl -H "Authorization: Bearer <token>" http://127.0.0.1:8000/api/v1/memory/vector/status/
```

```sql
SELECT status, count(*) FROM memory_vector_docs GROUP BY status;
SELECT status, count(*) FROM memory_operations GROUP BY status;
SELECT id,user_id,status,counts,error_code,finished_at
FROM memory_dreaming_runs ORDER BY created_at DESC LIMIT 20;
```

日志关注：`memory_vector_sync_failed`、`memory_operation_failed`、`memory_dreaming_message_failed`、`memory_vector_retrieval_failed`。日志不含正文与密钥。

## 11. 故障恢复

| 故障 | 行为 | 处理 |
| --- | --- | --- |
| Qdrant 不可用 | 聊天降级关键词；outbox 保留 pending；熔断 60s | 恢复 Qdrant 后 `sync_memory_vectors --once` |
| Embedding 不可用 | 同上 | 恢复服务后同步 |
| Worker 崩溃 | processing 超时回收；Dreaming 游标不推进 | 下个 timer 自动重试 |
| 向量索引丢失 | `reconcile` 检测 `missing_remote` | 对账或 `--rebuild` |
| 操作 attempts 耗尽 | Dreaming 记 `skipped` + 审计 | 人工检查 `memory_operations` |
| 用户删除数据 | `purge_user_data` 删 PG + best-effort 删 Qdrant | 之后 `reconcile` 清理残留 |

## 12. 回滚

1. `MEMORY_VECTOR_ENABLED=false`、`MEMORY_AUTO_WRITE_ENABLED=false`、`MEMORY_DREAMING_ENABLED=false`，重启 Web/Worker。
2. 停止 timer。
3. 结构回滚：`manage.py migrate memory 0002`。
4. 记忆数据不受影响；向量索引可重建。
