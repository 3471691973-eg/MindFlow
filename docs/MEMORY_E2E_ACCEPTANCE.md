# 长期记忆体系 — 最终验收清单

> 日期：2026-12-11
> 结论：**后端在真实 PostgreSQL + 真实 BGE ONNX + 真实 Qdrant + 真实 DeepSeek 下通过端到端验收；4 核/4GB 生产部署未验证，整体为“有条件通过”。**

## 状态定义

| 状态 | 含义 |
| --- | --- |
| 已实现 | 代码存在 |
| Mock | 纯 Mock 自动化测试通过 |
| 真实 | 真实 PostgreSQL/Qdrant/ONNX/故障注入验证通过 |
| 未验证 | 因外部条件未执行 |

## 验收表

| 验收项目 | 已实现 | Mock | 真实 | 未验证 / 说明 |
| --- | --- | --- | --- | --- |
| 代码审计 | ✅ | — | ✅ | 审计报告 [MEMORY_E2E_AUDIT.md](MEMORY_E2E_AUDIT.md) |
| 严重缺陷 | ✅ | — | ✅ | H1/H2 已修复；无未处理严重缺陷 |
| 自动记忆（确定性部分） | ✅ | ✅ | ✅ | 真实 DB/Qdrant；模型输出为注入候选 |
| 自动记忆（真实 DeepSeek） | ✅ | — | ✅ | 10 轮真实调用 / 7,627 tokens；纠正/重复/假设/第三人称符合预期 |
| 关系判断（add/update/supplement/conflict） | ✅ | ✅ | ✅ | 真实模型纠正 OpenAI→DeepSeek、PostgreSQL→MySQL 均 `updated` |
| Dreaming（增量/幂等/恢复） | ✅ | ✅ | ✅ | 真实 20 条消息 / 14,581 tokens；19 新增、二次 0 |
| 幂等队列 | ✅ | ✅ | ✅ | 真实 Worker 执行 archive；重试/超时测试 |
| 本地 ONNX 推理 | ✅ | — | ✅ | 512 维、归一化、中文/英文/混合 |
| Qdrant 读写/检索/过滤 | ✅ | ✅ | ✅ | 含重启持久化 12/12 |
| 混合检索 | ✅ | ✅ | ✅ | 关闭向量后目标不在关键词结果 → 语义召回成立 |
| 删除后不可注入 | ✅ | ✅ | ✅ | 删除即排除；Worker 后清向量 |
| 用户隔离 | ✅ | ✅ | ✅ | API + 关键词 + 向量 + Profile |
| never_mention | ✅ | ✅ | ✅ | Profile + 检索均排除 |
| 故障降级 | ✅ | ✅ | ✅ | Qdrant/Embedding 死端口；熔断 |
| 数据迁移 | ✅ | ✅ | ✅ | 独立 `mindflow_e2e` 已迁移；开发库未迁移 |
| Android API 契约 | ✅ | ✅ | ✅ | 401/404/分页/错误码/删除均已检查 |
| 性能 | ✅ | — | ✅ | 开发机实测；目标机未测 |
| 资源 | ✅ | — | ✅ | 进程 RSS 实测；4GB 为容量规划 |
| 部署文档 | ✅ | — | — | 已按真实版本/路径更新 |
| 生产部署 / systemd | ✅（配置） | — | ❌ | 未部署 |
| 真实 DeepSeek 端到端 | ✅ | — | ✅ | 30 次调用 / 22,208 tokens |
| Android 客户端 | — | — | ❌ | 按任务要求未修改 |

## 真实环境证据摘要

- `pytest`：**156 passed**。
- `manage.py check`：0 issues；`makemigrations --check`：No changes。
- E2E 场景 A–I：全部断言通过（详见 [MEMORY_E2E_TEST_REPORT.md](MEMORY_E2E_TEST_REPORT.md)）。
- Qdrant 重启：12 points → 12 points。
- 故障注入：Qdrant/Embedding 不可用时关键词回退命中，任务保留。
- 并发：同步中更新检测为 `stale`，最终向量为新文本。
- Dreaming：5 条消息首次新增 5、二次 0、重跑 `skipped=5` 且条目不增。
- 真实 DeepSeek：10 轮自动记忆 + 20 条 Dreaming，30 次调用 / 22,208 tokens；纠正/重复/假设/第三人称符合预期。

## 未验证 / 阻塞项

| 项 | 原因 | 需要 |
| --- | --- | --- |
| 复合事实的部分更新 | “Django+PostgreSQL” → “PostgreSQL 改 MySQL” 只替换单条，复合条目仍含 PostgreSQL | 后续 Dreaming 一致性合并或人工确认 |
| 反讽/引用识别 | 假设/否定/纠正/重复/第三人称已用真实模型验证，反讽与引用未覆盖 | 更多真实样本 |
| 4 核/4GB 实测与长时间 soak | 当前为 24 核/64GB 开发机 | 目标服务器或等价资源限制环境 |
| 生产 systemd / 备份恢复演练 | 未授权部署 | 用户授权 |
| Android 展示 | 任务禁止修改 Android | 后续 Android 任务 |

## 已知残余风险（接受）

1. 复合事实的部分更新（见上）。
2. Prompt Injection：用户可让模型把自己的内容写成记忆；只影响本人，确定性评分与敏感检测降低风险。
3. 量化模型相似度区间窄；已采用“绝对 0.42 + 相对 top 0.05”自适应门槛，换模型需重新校准。
4. Dreaming 每条消息一次 LLM 调用，成本随消息量增长。
5. Embedding 服务无鉴权，必须 loopback + 防火墙。
6. 操作 attempts 耗尽后 Dreaming 记 `skipped` 并审计，需人工查看。

## 最终结论

- **后端真实闭环通过**：PostgreSQL、Qdrant、BGE ONNX、DeepSeek、Worker、混合检索、删除、隔离、降级均已真实验证。
- **真实 DeepSeek 已验证**：自动记忆 10 轮 + Dreaming 20 条，共 30 次调用 / 22,208 tokens。
- **不能宣称“4 核/4GB 生产已验证”**：未在目标机部署。
- **不能宣称“Android 已接入”**：未修改客户端。
- **复合事实部分更新**需后续增强。

待目标服务器可用后，按 [MEMORY_DEPLOYMENT.md](development/MEMORY_DEPLOYMENT.md) 部署并复跑 `tools/e2e_memory_check.py` 与真实模型脚本。
