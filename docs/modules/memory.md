# 模块：长期记忆（M1-C）

> 状态：已测试（后端）；Android 记忆页尚未接入
> 优先级：P0
> 最后更新：2026-12-10
> 相关：[API §12](../api/API_CONVENTIONS.md) · [数据库 §5.10](../database/DATABASE.md) · [AI 规范 §4.3](../ai/AI_GUIDELINES.md)

## 1. 模块目标

建立三层长期记忆：常驻 Profile、结构化条目、原始对话档案；支持候选确认、检索、模式切换和四种遗忘。

## 2. 实现

- 模型：`MemoryEntry`、`MemoryProfile`、`MemoryProfileSnapshot`、`MemorySettings`、`MemoryCandidate`、`MemoryNeverMention`、`MemoryAuditLog`；迁移 `memory.0001_initial`。
- Profile：由 active、未过期、未 `never_mention` 条目生成；≤1200 字符；版本 + 快照；客户端只读。
- 条目：8 分类、4 状态、keywords、importance、source/evidence、expires、never_mention、superseded_by、conflict_group。
- 写入：精确 hash + 关键词近似查重；近似返回 409；容量默认 200；敏感检测拒写；审计不存正文。
- 检索：PostgreSQL + 关键词/bigram + importance/recency，Top-K 默认 8；无向量库。
- 候选：对话后提取 → pending → 用户确认/拒绝/修改；确认后才 active 并重建 Profile。
- 模式：normal/readonly/off；off 不检索/不写/不生成候选。
- 遗忘：entry 归档、turn 归档该轮派生记忆、never_mention、disable；原话不随普通归档删除。
- 彻底删除服务 `purge_user_data` 已实现但未暴露危险接口。

## 3. 测试

`tests/test_memory.py`、`tests/test_joint_flow.py`：

- 写入/幂等/近似重复/非法分类/重要度/容量。
- Profile 生成、1200 限制、快照、归档排除。
- 敏感信息（手机号、密码、身份证、健康）拒写。
- 候选提取/确认/拒绝/修改/不重复建议。
- 四种遗忘、never_mention、模式切换、跨用户 API 隔离。
- 并发相同写入只保留一条 active。
- 记忆检索失败时 AI 对话降级；off 不注入。
- 联合流程：注册→登录→对话→候选→确认→Profile→下一轮召回。

实际：全量 **91 passed**；记忆相关 36 个。

## 4. 候选提取 Worker 运维

聊天成功后只创建 `memory_extraction_jobs`，不等待第二次 LLM 调用。Worker 是独立管理命令，不需要 Celery/Redis 队列：

```bash
# 处理一批后退出（适合 systemd timer / cron）
cd backend
.venv/Scripts/python.exe manage.py process_memory_extraction_jobs --once

# 常驻模式（适合 systemd service）
.venv/Scripts/python.exe manage.py process_memory_extraction_jobs --loop --limit 20 --sleep 5
```

- 停止：向进程发送 SIGTERM/SIGINT；正在处理的 job 若被中断，超过 `MEMORY_EXTRACTION_STALE_MINUTES` 后转为 failed，可再次领取。
- 并发：多个 Worker 可同时运行；`claim_job` 使用 PostgreSQL `select_for_update(skip_locked=True)`，不会重复领取同一行（PostgreSQL 9.5+，当前 16.16 支持）。
- 幂等：`user_message_id` 为 OneToOne，同一消息只创建一个 job；候选写入继续由现有查重逻辑兜底。
- 重试：`attempts` 达到 `MEMORY_EXTRACTION_MAX_ATTEMPTS` 后不再领取；失败记录 `error_code`，可通过管理命令或数据库查看。
- 未运行 Worker：job 保持 pending，不会静默消失；聊天本身不受影响。
- 监控：查看 `memory_extraction_jobs` 的 pending/failed 数量和 Worker 输出统计。

systemd 示例（仅文档，未部署）：

```ini
[Unit]
Description=MindFlow memory extraction worker
After=network.target postgresql.service redis.service

[Service]
WorkingDirectory=/srv/mindflow/backend
EnvironmentFile=/srv/mindflow/backend/.env
ExecStart=/srv/mindflow/backend/.venv/bin/python manage.py process_memory_extraction_jobs --loop
Restart=always
KillSignal=SIGTERM

[Install]
WantedBy=multi-user.target
```

## 5. 已知问题

- 开发库尚未执行 `memory.0001` 迁移。
- 无 pgvector/向量检索；近似判断基于关键词/bigram，不是语义模型。
- 无完整 Dreaming 夜间整理、自动合并和容量整理 UI；只有基础服务与数据结构。
- 候选提取依赖 LLM，Mock 验证；真实模型提取质量未验证；Worker 必须单独启动。
- 彻底删除未提供 HTTP 接口，需额外确认流程。
- Android 记忆页尚未开发。
