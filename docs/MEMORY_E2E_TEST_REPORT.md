# 长期记忆体系 — 真实端到端测试报告

> 日期：2026-12-11
> 结论：**真实 PostgreSQL + 真实 BGE ONNX + 真实 Qdrant + 真实 DeepSeek 的端到端闭环通过；复合事实的部分更新为已知残余问题。**

## 1. 测试环境（实测）

| 项 | 值 |
| --- | --- |
| OS | Windows 11（开发机） |
| Python | 3.11.9 |
| Django | 5.2.20 |
| PostgreSQL | 16.16，`127.0.0.1:5432` |
| Qdrant Server | **1.20.3**（Windows 原生二进制，HTTP 6333 / gRPC 6334） |
| qdrant-client | **1.20.0** |
| Embedding | BGE-small-zh-v1.5 ONNX（Xenova 导出；量化 23MB；512 维） |
| Embedding 服务 | `uvicorn app:app --host 127.0.0.1 --port 8123` |
| DeepSeek | Key 已配置（本地 `.env`，不提交）；实测模型 `deepseek-flash` |
| 联调数据库 | `mindflow_e2e`（独立创建并执行全部迁移） |
| 开发数据库 | `mindflow`，**未迁移**（`showmigrations memory` 全为 `[ ]`） |
| 测试数据 | 随机后缀测试用户，不使用真实用户数据 |

## 2. 真实 ONNX 推理

### 2.1 模型确认

- 模型来源：`Xenova/bge-small-zh-v1.5`（`BAAI/bge-small-zh-v1.5` 的 ONNX 导出），通过 `hf-mirror.com` 下载。
- `config.json`：`hidden_size=512`、`max_position_embeddings=512`、`model_type=bert`、4 层。
- ONNX 输入：`input_ids`、`attention_mask`、`token_type_ids`；输出：`last_hidden_state`。
- 预处理：CLS（首 token）池化 + L2 归一化；`tokenizers` 截断到 512。

> 说明：`BAAI/bge-small-zh-v1.5` 原仓库未提供 `onnx/model.onnx`，本次使用 Xenova 的 ONNX 导出；量化版与全精度版均验证。未使用随机向量。

### 2.2 推理结果

| 测试 | 结果 |
| --- | --- |
| 中文短句/长句/英文/中英混合 | 全部返回 512 维 |
| 数值 | 全部有限（无 NaN/Inf） |
| 范数 | 1.000000（L2 归一化） |
| 相同输入重复 | 结果稳定 |
| 批量 | batch 8 = 24.4ms；batch 32 = 39.6ms（含 HTTP） |
| 单条延迟 | p50 14.2ms / p95 约 39ms |
| 量化模型 RSS | 128.7MB |
| 全精度模型 RSS | 223.6MB（延迟 17.9ms） |

语义相似度（余弦，量化模型）：

| 文本 A | 文本 B | 相似度 |
| --- | --- | --- |
| 用户正在开发个人 AI 助手 MindFlow | 我最近在做的那个私人 AI 项目叫什么？ | **0.5921** |
| 用户正在开发个人 AI 助手 MindFlow | 用户喜欢喝咖啡 | 0.5315 |
| 用户长期使用 Django 和 PostgreSQL | 我平时用什么数据库写后端 | 0.5360 |
| 用户计划今年准备英语六级 | 我今年有什么考试计划 | 0.5632 |
| 用户喜欢喝美式咖啡 | 用户喜欢喝咖啡 | 0.9030 |

**观察**：量化模型把相关/无关分数压缩得较近（0.59 vs 0.53），因此没有设置向量分数阈值，依赖 RRF + PostgreSQL 回查 + 重要性排序。全精度模型分数略低，内存高约 95MB；本次推荐量化版。

## 3. 真实 Qdrant

| 操作 | 结果 |
| --- | --- |
| 创建 collection（512 维 Cosine） | ✅ |
| upsert 两个用户真实向量 | ✅ |
| 语义检索 + `user_id` 过滤 | ✅ 用户 1 只返回 entry 1001；用户 2 只返回 entry 2001 |
| 更新向量（同一 point id） | ✅ payload `content_hash` 更新 |
| `exists()` | ✅ |
| 删除单点 | ✅ |
| 按用户删除 | ✅ |
| 重启后持久化 | ✅ 重启前 12 points → 重启后 **12 points，status=green** |
| Payload | 仅 `user_id/entry_id/category/importance/status/content_hash/updated_at`，不含正文 |

## 4. 端到端场景（真实基础设施）

脚本：`backend/tools/e2e_memory_check.py --reset`，库 `mindflow_e2e`，collection `mindflow_e2e_memory`。

| 场景 | 结果 |
| --- | --- |
| **A 首次记忆** | 2 条候选全部自动写入；2 条向量同步成功；Profile 含 MindFlow |
| **B 偏好修改** | 新偏好 `updated=1`；旧条目 `superseded`，`superseded_by=4`；Profile 不再含 OpenAI |
| **C 第三人称** | `我的同学…` 进入 pending（1 条），**未**自动写成用户事实 |
| **D 语义召回** | 查询“我最近在忙的那个私人助理软件是啥”；目标 MindFlow（id=2）被召回；**关闭向量后关键词结果不含 id=2**（证明是语义召回） |
| **E 遗忘/删除** | 删除前命中 [2,4,1]；删除后（向量 Worker 尚未执行）[4,1]；Worker 后 [4,1]；Profile 不再含 MindFlow |
| **F 用户隔离** | Alice 检索不含 Bob 的咖啡记忆（id=5）；Bob 检索只含自己的 |
| **G never_mention** | 政治条目 id=6 不进入检索；Profile 不含“政治” |
| **H Dreaming** | 5 条消息 → 5 条新增、5 次操作、5 次向量同步；第二次运行处理 0 条；重置游标重跑 `skipped=5`，条目数保持 5 |
| **I 操作 Worker** | archive 操作真实执行，条目变为 archived |

Dreaming 25 条消息批次（独立测试）：

```json
{"messages":25,"candidates":25,"operations":25,"succeeded":25,"failed":0,
 "add":23,"drop":2,"active_entries":23,"duration_s":0.422}
```

> 2 条被丢弃的是“用户有一个妹妹/女朋友”这类第三人称、非第一人称证据的候选；按设计不自动写成用户事实。

## 5. 故障注入（真实）

| 故障 | 实际结果 |
| --- | --- |
| Qdrant 指向死端口（`127.0.0.1:6399`） | 检索异常被捕获，**关键词回退命中**；向量文档保持 `pending`；聊天不失败 |
| Embedding 指向死端口（`127.0.0.1:6399`） | 检索异常被捕获，**关键词回退命中**；向量文档保持 `pending` |
| 模拟 Worker 崩溃（文档 `processing` + 超时） | `recover_stale` 重置后重新同步成功 |
| 失败文档重试 | `failed` + attempts=1 被重新领取并同步成功 |
| Dreaming 重跑 | 幂等，`skipped=5`，无重复条目 |
| 并发更新与同步 | Worker 检测 `stale`，不覆盖新状态；最终向量为新文本 |

## 6. 真实 DeepSeek 自动记忆与 Dreaming

Key 已配置在本地 `.env`（不提交）。脚本：`tools/e2e_real_llm_check.py --reset`。

### 6.1 自动记忆 10 轮

| 轮次 | 模型输出/决策 | 结果 |
| --- | --- | --- |
| 身份/项目 | 2 条候选 | 2 条自动写入 |
| 技术栈 | 1 条 | 1 条自动写入 |
| 纠正 OpenAI → DeepSeek | 1 条，跨类别实体匹配（OpenAI） | **`updated=1`**，旧 OpenAI `superseded` |
| 短期计划“明天社团活动” | 0 条 | 未保存 |
| 第三人称“我的同学…” | 1 条 | **pending**，未写成用户事实 |
| 假设“如果我以后学 Rust…” | 2 条 | **2 条丢弃**（hypothetical） |
| 否定“不喜欢加班” | 1 条 | 自动写入 |
| 重复 Django/PostgreSQL | 1 条 | **noop**（containment duplicate） |
| 冲突“不用 PostgreSQL，改 MySQL” | 1 条 | **`updated=1`**，旧 PostgreSQL `superseded` |
| “以后不要再提政治” | 1 条 + 创建 never_mention topic | 条目被 never_mention 过滤 |

真实模型调用：**10 次 / 7,627 tokens**（prompt 6,720 + completion 907），单次约 1.5s。
最终 Profile 不再包含 OpenAI；包含 DeepSeek、MySQL、Django 等当前事实。
语义查询“我最近在忙的那个私人助理软件是啥”命中身份条目与 **MindFlow 项目条目**；
查询“政治”返回空（topic 过滤）。

### 6.2 Dreaming 20 条消息

| 运行 | 结果 |
| --- | --- |
| 第一次 | 20 条消息 → 20 候选 → **19 新增 / 1 丢弃**；20 次操作成功；向量同步 |
| 第二次 | 0 条消息，条目数保持 19 |
| 调用量 | **20 次 / 14,581 tokens**（prompt 13,342 + completion 1,239） |

### 6.3 残余问题

- **复合事实的部分更新**：用户先说“长期使用 Django 和 PostgreSQL”，后说“不用 PostgreSQL，改 MySQL”。系统正确 supersede 了“PostgreSQL 数据库”条目，但保留的“Django 和 PostgreSQL 进行后端开发”仍含 PostgreSQL，Profile 可能同时出现 MySQL 与 PostgreSQL。当前不做自动改写复合条目，避免误删 Django 部分；需后续 Dreaming 一致性合并或人工确认。
- 单次真实模型延迟约 1.5s，Dreaming 20 条约 30s 网络时间；成本随消息量线性增长。

## 7. API / Android 契约检查（真实 e2e 库）

| 接口 | 结果 |
| --- | --- |
| 未认证访问 entries | 401 |
| 创建条目 | 201，返回 `confidence` |
| 列表分页 | 200，`count/next/previous/results` |
| 详情 / 修改 | 200 / 200 |
| 跨用户详情 / 修改 | 404 / 404 |
| 搜索 | 200，`{query, results}` |
| 审计 | 200，分页，`details` 不含正文 |
| 设置 GET/PATCH | 200 / 200，含阈值与开关 |
| Dreaming POST | 202；重复触发 409 `MEMORY_DREAMING_RUNNING` |
| Dreaming 列表 | 200 |
| 向量状态 | 200，`enabled/available/counts` |
| 候选列表 | 200，分页 |
| 逻辑删除 | 204；删除后详情 404 |

未修改 Android 代码。

## 8. 复现方式

```bash
# 1. PostgreSQL（开发机自带便携实例）
#    启动 127.0.0.1:5432

# 2. Qdrant 1.20.3
cd ~/.mindflow-tools/qdrant
QDRANT__STORAGE__STORAGE_PATH=".../storage" ./qdrant.exe

# 3. Embedding（量化模型）
cd backend/tools/embed_server
EMBED_MODEL_DIR=./models/bge-small-zh-v1.5 .venv/Scripts/python.exe -m uvicorn app:app --host 127.0.0.1 --port 8123

# 4. 独立联调库（已创建并迁移）
#    如需重建：创建 mindflow_e2e 后
DATABASE_URL=.../mindflow_e2e python manage.py migrate

# 5. 端到端
cd backend
MEMORY_VECTOR_ENABLED=true \
MEMORY_QDRANT_URL=http://127.0.0.1:6333 \
MEMORY_QDRANT_COLLECTION=mindflow_e2e_memory \
MEMORY_EMBEDDING_URL=http://127.0.0.1:8123/v1 \
.venv/Scripts/python.exe tools/e2e_memory_check.py --reset
```

## 9. 验证层次声明

| 层次 | 状态 |
| --- | --- |
| 纯 Mock 单元/集成测试 | ✅ 156 passed |
| 真实 PostgreSQL（独立库） | ✅ |
| 真实 Qdrant 读写/检索/重启持久化 | ✅ |
| 真实 BGE ONNX 推理 | ✅ |
| 真实 DeepSeek 调用 | ✅ 自动记忆 10 次 + Dreaming 20 次 |
| 生产服务器部署 / systemd | ❌ 未执行 |
| Android 客户端 | ❌ 未修改、未验证 |
