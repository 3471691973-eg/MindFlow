# 模块：AI 对话（M1-B）

> 状态：已测试（后端，Mock LLM）；真实 DeepSeek 未验证；Android 对话页已接入（未联调）
> 优先级：P0
> 最后更新：2026-12-10
> 相关：[API §9](../api/API_CONVENTIONS.md) · [AI 规范](../ai/AI_GUIDELINES.md) · [架构 §5.2](../architecture/OVERVIEW.md)

## 1. 模块目标

实现可持久化、多轮、有人格约束的 AI 对话；所有模型调用经后端 Provider，不在 View 中直连。

## 2. 实现

- `Conversation` / `Message` 模型与迁移 `ai.0001_initial`。
- `DeepSeekClient`：Python 标准库 `urllib`；超时、429/5xx 重试、4xx/空响应/格式异常映射；不记录正文与密钥。
- `LLMClient` 接口与 `get_llm_client()`，为未来 provider 预留。
- Prompt：`apps/ai/prompts/persona/v1.md`、`chat/system/v1.md`、`memory_extraction/v1.md`；版本记录在 assistant metadata。
- `ChatService`：保存用户消息 → 构建上下文（Profile + Top-K 记忆 + 最近历史）→ 调模型 → 保存 assistant；失败保留用户消息并标记 failed。
- 上下文：Profile 已包含的条目不重复注入；记忆块受 `MEMORY_CONTEXT_MAX_CHARS` 限制；检索为关键词 + 可选向量（RRF），向量故障自动降级。
- 记忆写入选代：对话成功后入队提取；Worker 现在走自动记忆（高置信度直接写、中等进候选）。
- 幂等：`client_message_id` 同一会话唯一；重复请求返回已有结果。
- 会话 CRUD、消息分页、软删除。
- 记忆候选提取改为异步：对话成功后仅在同一事务外写入 `memory_extraction_jobs`，不等待第二次 LLM 调用；由 `process_memory_extraction_jobs` Worker 处理（见 [memory 模块 §4](memory.md)）。
- 入队失败只记录日志，不影响对话响应；候选 job 幂等键为 `user_message_id`。

## 3. 关键行为

- 未配置 `DEEPSEEK_API_KEY` → `503 AI_CONFIGURATION_ERROR`，不伪造成功。
- 超时 504、上游错误 502、限流 429、空响应 422、格式异常 422、上下文超限 400。
- 失败响应 details 含 `conversation_id`、`user_message_id`、`assistant_message_id`、`retryable`。
- 上下文预算：`AI_MAX_CONTEXT_TOKENS - AI_MAX_TOKENS`；历史默认 20 条；当前消息不截断。
- 记忆读取失败降级为无记忆对话；记忆 off 时不注入。
- 第一版非流式。

## 4. 测试

`tests/test_ai_chat.py`、`tests/test_joint_flow.py`：会话 CRUD、发送/历史、多轮、幂等、跨用户、空/超长、成功、配置错误、超时、上游错误、限流、空回复、格式异常、记忆降级、Profile 注入、Prompt 人格、DeepSeek 无 Key、记忆关闭不注入、联合流程。

实际（2026-12-11）：全量 **156 passed**；AI 相关 20 个。

## 5. 已知问题

- **未调用真实 DeepSeek**：本地 `.env` 无 Key，全部为 Mock；不能宣称真实模型联调成功。
- 无 SSE/流式；无 token 精确计数（仅使用供应商 usage）。
- 候选提取仍需一次模型调用，但已移出聊天请求线程；必须单独运行 Worker。
- 开发库尚未执行 `ai.0001`、`ai.0002` 迁移。
- 未实现每日 AI 配额（仅限流），未建 `ai_usage_logs`。
- Android 对话页已接真实接口（会话创建、历史加载、发送消息、`client_message_id` 幂等）；尚未与真实后端联调，错误态按 503/502/504 文案展示。
- Android 侧当前只维护一个本地 conversation_id，未实现会话列表/切换与流式回复。
