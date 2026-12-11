# 本地 Embedding 服务（BGE-small-zh-v1.5 ONNX）

> 状态：代码已实现，**真实 ONNX 推理未在本仓库环境验证**。
> 该服务是独立进程，Django 不导入它；模型文件不入库。

## 为什么需要它

MindFlow 的向量检索需要把记忆正文和查询编码成向量。用户记忆属于隐私数据，
**不得**发送到第三方 Embedding API。Hermes Custom 原版使用本地
`BGE-small-zh-v1.5`（512 维，ONNX 量化约 24MB）+ 自建 HTTP 服务；本目录是
兼容该接口的实现。

## 模型信息（与 Hermes 原版一致）

| 项 | 值 |
| --- | --- |
| 模型 | `BAAI/bge-small-zh-v1.5` |
| 维度 | 512 |
| 最大长度 | 512 tokens |
| 池化 | CLS（首 token） |
| 归一化 | L2 |
| 推理 | ONNX Runtime CPU |

## 准备模型文件

`BAAI/bge-small-zh-v1.5` 原仓库**没有** `onnx/model.onnx`。使用 `Xenova/bge-small-zh-v1.5`
的 ONNX 导出（同一模型），从镜像下载：

```bash
mkdir -p backend/tools/embed_server/models/bge-small-zh-v1.5
cd backend/tools/embed_server/models/bge-small-zh-v1.5

# 量化版（23MB，推荐；实测 RSS ≈132MB，单条约 14ms）
curl -L -o model.onnx \
  https://hf-mirror.com/Xenova/bge-small-zh-v1.5/resolve/main/onnx/model_quantized.onnx
curl -L -o tokenizer.json \
  https://hf-mirror.com/Xenova/bge-small-zh-v1.5/resolve/main/tokenizer.json
curl -L -o config.json \
  https://hf-mirror.com/Xenova/bge-small-zh-v1.5/resolve/main/config.json

sha256sum model.onnx tokenizer.json config.json
```

期望校验值：

| 文件 | SHA-256 |
| --- | --- |
| 量化 `model.onnx` | `15b717c382bcb518ba457b93ea6850ede7f4f1cd8937454aa06972366cd19bcc` |
| 全精度 `model.onnx` | `69a0b846f4f116b5e6aabf9546ea6754d02264f3211a13a1bd69b31b8040749a` |
| `tokenizer.json` | `48cea5d44424912a6fd1ea647bf4fe50b55ab8b1e5879c3275f80e339e8fae26` |
| `config.json` | `d4193ead3a810fd694fa8a31d7fc72fbaebc0668b603e398734bf2f6538ff42f` |

全精度版（91MB，RSS ≈224MB）把 URL 换成 `onnx/model.onnx`。

目录应包含：

```
models/bge-small-zh-v1.5/
├── model.onnx
├── tokenizer.json
└── config.json
```

**不要把模型文件提交进 Git。** 根目录 `.gitignore` 已忽略 `models/` 与 `*.onnx`。

## 已验证（2026-12-11，Windows 开发机）

- 模型：`hidden_size=512`，`max_position_embeddings=512`，输入 `input_ids/attention_mask/token_type_ids`，输出 `last_hidden_state`。
- 中文、英文、中英混合均返回 512 维；所有值有限；L2 范数 1.000000。
- 单条 p50 14.2ms / p95 约 39ms；batch 8 = 24.4ms；batch 32 = 39.6ms。
- 量化 RSS 128.7–131.8MB；全精度 223.6MB。
- 语义示例：`用户正在开发个人 AI 助手 MindFlow` 与 `我最近在做的那个私人 AI 项目叫什么？` 余弦 0.5921；与 `用户喜欢喝咖啡` 0.5315。
- 量化模型相似度区间较窄，**不建议**未校准就设置向量分数阈值。

## 启动

```bash
cd backend/tools/embed_server
python -m venv .venv
.venv/Scripts/activate            # Windows
pip install -r requirements.txt

EMBED_MODEL_DIR=./models/bge-small-zh-v1.5 \
  uvicorn app:app --host 127.0.0.1 --port 8123
```

验证：

```bash
curl http://127.0.0.1:8123/health
curl -s http://127.0.0.1:8123/v1/embeddings \
  -H 'Content-Type: application/json' \
  -d '{"model":"bge-small-zh-v1.5","input":["用户喜欢喝咖啡"]}'
```

返回的 `embedding` 长度应为 512。

## systemd 示例（未部署）

```ini
[Unit]
Description=MindFlow local embedding service
After=network.target

[Service]
WorkingDirectory=/srv/mindflow/backend/tools/embed_server
Environment=EMBED_MODEL_DIR=/srv/mindflow/models/bge-small-zh-v1.5
ExecStart=/srv/mindflow/backend/tools/embed_server/.venv/bin/uvicorn app:app --host 127.0.0.1 --port 8123
Restart=always
MemoryMax=700M
KillSignal=SIGTERM

[Install]
WantedBy=multi-user.target
```

## 资源与限制

- 常驻内存（本仓库实测）：量化版 **128.7–131.8MB**；全精度版 **223.6MB**。
- `onnxruntime` 的线程数默认跟随 CPU；4 核机器建议设置
  `OMP_NUM_THREADS=2` 避免与其他 Worker 抢核。
- 服务不可用时：Django 的向量检索自动降级为关键词检索，记忆写入不受影响，
  向量同步任务保留待重试；检索侧有 60s 熔断避免重复超时。
- 服务无鉴权：必须只监听 `127.0.0.1`。
