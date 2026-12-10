# MindFlow API 契约规范

> 状态：**契约基线（已设计，2026-12-10）**
> 版本：`v1`
> 适用：Android 客户端 ↔ Django 后端。两端必须以此为准，不得各自定义数据结构。
>
> 机器可读规范：由 `drf-spectacular` 生成的 [openapi.yaml](openapi.yaml)（2026-12-10 快照）。
> 生成文件禁止手改；Markdown 契约与生成结果冲突时，先修正代码/文档并重新生成，不允许长期不一致。

---

## 1. 基础约定

| 项 | 约定 |
| --- | --- |
| Base URL（生产） | `https://<api-domain>/api/v1`（域名待定） |
| Base URL（本地模拟器） | `http://10.0.2.2:8000/api/v1` |
| Base URL（真机局域网） | `http://<开发机IP>:8000/api/v1`（仅 debug） |
| 编码 | UTF-8 |
| 请求/响应 | `application/json`（文件上传除外） |
| 路径风格 | 小写复数名词，`kebab-case` 仅用于多词资源 |
| 字段命名 | `snake_case` |
| 认证 | `Authorization: Bearer <access_token>` |
| 请求追踪 | 可选 `X-Request-Id`；服务端生成并在响应头返回 |
| 版本 | URL 主版本 `/api/v1/`；破坏性变更升级到 `v2` |
| 时间 | RFC 3339 UTC，如 `2026-12-10T09:31:00Z` |
| 时区 | 服务端统一 UTC；客户端按用户时区展示 |
| ID | JSON number（int64），客户端用 `Long`；ID 无语义，不得解析 |

### 1.1 版本演进

- `v1` 内只做**向后兼容**变更：新增可选字段、新增接口、新增枚举值的接收容忍。
- 破坏性变更（删除字段、改语义、改类型、必填化）必须新建 `/api/v2/`，并给出迁移期。
- 客户端必须忽略未知响应字段；服务端必须忽略未知请求字段（便于版本错位）。
- 枚举：客户端对未知值必须降级展示，不得崩溃。

---

## 2. 认证

### 2.1 令牌

| 令牌 | 有效期 | 存储 | 说明 |
| --- | --- | --- | --- |
| access | 30 分钟 | Android 加密存储 | 放入 `Authorization` |
| refresh | 30 天 | Android 加密存储 | 只用于刷新，不放在请求头以外的地方 |

- 使用 JWT（`djangorestframework-simplejwt`）。
- refresh 轮换：每次刷新返回新的 access + refresh，旧 refresh 立即失效并加入黑名单。
- 客户端并发请求遇到 401 时，只允许**一个**刷新请求，其余请求等待结果后重放一次。
- 刷新失败（refresh 过期/吊销）→ 清除本地令牌，跳转登录页。
- 退出登录调用 `/auth/logout` 吊销 refresh；即使请求失败，客户端也必须清除本地令牌。

### 2.2 受保护接口

除以下接口外，全部需要认证：

```
POST /auth/register
POST /auth/login
POST /auth/refresh
POST /auth/logout     # 仅凭请求体中的 refresh 吊销，不要求 access
```

未认证返回 `401 AUTH_REQUIRED`；令牌过期返回 `401 AUTH_TOKEN_EXPIRED`；权限不足返回 `403 AUTH_PERMISSION_DENIED`。

---

## 3. 响应格式与错误

### 3.1 成功响应

**不使用 `{code, data}` 包裹。** 成功时直接返回资源或分页对象，HTTP 状态码表达结果。

| 场景 | 状态码 | 响应体 |
| --- | --- | --- |
| 查询成功 | 200 | 资源对象 / 分页对象 |
| 创建成功 | 201 | 新资源对象 |
| 异步任务已接受 | 202 | 任务状态对象 |
| 删除成功 | 204 | 无响应体 |
| 批量处理 | 200 | 逐条结果 |

### 3.2 错误响应

所有非 2xx 响应统一为：

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "请求参数不合法",
    "details": {
      "email": ["该邮箱已被注册"]
    },
    "request_id": "req_01J9Z3K4T5M6N7P8Q9R0S1T2V3"
  }
}
```

- `code`：稳定错误码，客户端据此分支，不解析 `message`。
- `message`：面向用户/开发者的简短中文，可调整，不作为契约。
- `details`：可选，字段校验错误为 `field -> string[]`；其他错误为对象或 null。
- `request_id`：服务端请求标识，用于日志排查；客户端日志应记录。
- 不泄露堆栈、SQL、内部路径、凭证。

### 3.3 错误码表

| code | HTTP | 含义 | 客户端建议 |
| --- | --- | --- | --- |
| `VALIDATION_ERROR` | 400 | 参数缺失/格式错误 | 展示字段错误 |
| `AUTH_REQUIRED` | 401 | 未携带或格式错误的令牌 | 跳登录 |
| `AUTH_TOKEN_EXPIRED` | 401 | access 过期 | 刷新后重试一次 |
| `AUTH_TOKEN_INVALID` | 401 | 令牌非法/refresh 失效 | 清除令牌，登录 |
| `AUTH_INVALID_CREDENTIALS` | 401 | 邮箱或密码错误 | 提示，不区分具体原因 |
| `AUTH_PERMISSION_DENIED` | 403 | 无权访问 | 提示无权限 |
| `USER_NOT_FOUND` | 404 | 用户不存在 | — |
| `CONVERSATION_NOT_FOUND` | 404 | 会话不存在或不属于当前用户 | 返回列表 |
| `MESSAGE_NOT_FOUND` | 404 | 消息不存在或不属于当前用户 | 返回列表 |
| `TASK_NOT_FOUND` | 404 | 任务不存在或不属于当前用户 | 返回列表 |
| `MEMORY_NOT_FOUND` | 404 | 记忆不存在或不属于当前用户 | 返回列表 |
| `CONNECTION_NOT_FOUND` | 404 | 平台连接不存在 | 返回列表 |
| `SYNC_NOT_FOUND` | 404 | 同步记录不存在 | — |
| `CONFLICT` | 409 | 唯一约束冲突（非幂等场景） | 提示并刷新 |
| `TASK_STATE_INVALID` | 409 | 任务状态不允许该操作 | 刷新任务 |
| `IDEMPOTENCY_CONFLICT` | 409 | 相同幂等键但请求体不同 | 视为客户端 bug，上报 |
| `RATE_LIMITED` | 429 | 触发限流 | 按 `Retry-After` 退避 |
| `AI_QUOTA_EXCEEDED` | 429 | 用户 AI 配额用尽 | 提示次日/联系管理员 |
| `AI_UPSTREAM_ERROR` | 502 | 模型服务错误 | 可重试 |
| `AI_TIMEOUT` | 504 | 模型调用超时 | 可重试 |
| `AI_OUTPUT_INVALID` | 422 | 模型输出未通过校验 | 提示重新提取 |
| `PLATFORM_NOT_CONNECTED` | 409 | 平台未连接或已失效 | 引导重新连接 |
| `PLATFORM_AUTH_FAILED` | 400 | 平台凭证校验失败 | 重新填写凭证 |
| `PLATFORM_API_ERROR` | 502 | 平台接口失败 | 稍后重试 |
| `FILE_TOO_LARGE` | 413 | 文件超限 | 压缩/拒绝 |
| `UNSUPPORTED_MEDIA_TYPE` | 415 | 文件类型不允许 | 提示支持的类型 |
| `INTERNAL_ERROR` | 500 | 未预期错误 | 展示通用错误 + request_id |

> 新增错误码必须更新本表，并同步 Android 映射与后端常量。

---

## 4. 通用数据类型

| 类型 | JSON 表示 | 规则 |
| --- | --- | --- |
| ID | number | 正整数，int64；不保证连续 |
| 时间 | string | UTC RFC 3339；服务端带 `Z` |
| 日期 | string | `YYYY-MM-DD`，仅用于纯日期场景（当前无） |
| 布尔 | boolean | `true` / `false`，不用 0/1 |
| 枚举 | string | 小写 `snake_case` |
| 金额 | — | MVP 不涉及；未来用字符串十进制，不用 float |
| 置信度 | number | `0.0` ~ `1.0`，最多 2 位小数 |
| 空值 | null | 响应中可空字段显式返回 `null` |
| 大文本 | string | 单条消息正文上限 20,000 字符 |

### 4.1 时间与时区

- 数据库存 `timestamptz`，服务端以 UTC 序列化。
- 用户资料含 `timezone`（IANA 名称，如 `Asia/Shanghai`），仅用于客户端展示与 AI 上下文。
- 客户端不得把本地时间字符串直接传给服务端；必须转换为 UTC 或使用服务端返回的原值。
- `due_at` 等业务时间同样使用 UTC 时刻；纯日期提醒在 P2 再定义。

### 4.2 枚举

| 枚举 | 值 |
| --- | --- |
| 消息来源 `source` | `android_notification` / `android_share` / `dingtalk` / `feishu` |
| 消息类型 `content_type` | `text`（MVP）；`image` / `file` 为 P1 |
| AI 状态 `ai_status` | `pending` / `processing` / `processed` / `failed` / `skipped` |
| 任务状态 `status` | `suggested` / `todo` / `doing` / `done` / `cancelled` |
| 任务优先级 `priority` | `low` / `medium` / `high` |
| 任务来源 `source` | `manual` / `ai_extraction` |
| 记忆类型 `type` | `profile` / `preference` / `fact` / `relationship` |
| 记忆状态 `status` | `active` / `archived` |
| 平台 `platform` | `dingtalk` / `feishu` |
| 连接状态 `status` | `pending` / `active` / `expired` / `revoked` / `error` |
| 同步状态 `status` | `queued` / `running` / `succeeded` / `failed` / `partial` |
| AI 消息角色 `role` | `user` / `assistant` |

---

## 5. 分页、筛选、排序

### 5.1 分页

请求参数：

| 参数 | 类型 | 默认 | 约束 |
| --- | --- | --- | --- |
| `page` | int | 1 | ≥ 1 |
| `page_size` | int | 20 | 1–100 |

响应：

```json
{
  "count": 128,
  "next": "https://api.example.com/api/v1/messages?page=3&page_size=20",
  "previous": "https://api.example.com/api/v1/messages?page=1&page_size=20",
  "results": []
}
```

- `next` / `previous` 为绝对 URL 或 `null`；客户端可使用，也可自行递增 `page`。
- 超出范围返回空 `results`，不报错。
- 消息列表数据量大，未来可能迁移到游标分页；迁移时保留 `page` 参数兼容一个版本。

### 5.2 筛选与排序

- 只允许文档中列出的筛选参数；未知参数忽略。
- 排序使用 `ordering`，白名单字段；前缀 `-` 表示倒序。
- `since` / `before` 为 UTC 时间，左闭右开语义在字段说明中注明。
- `search` 为大小写不敏感的包含匹配（MVP），最长 100 字符；不是全文检索。

---

## 6. 幂等与重试

| 场景 | 机制 |
| --- | --- |
| 消息上报 | `client_message_id`（UUID）唯一；重复返回已有 `id` |
| 创建任务 | `client_request_id`（UUID）唯一；重复返回已有任务（200） |
| 刷新令牌 | refresh 轮换；旧 refresh 失效 |
| 平台事件 | `external_id` 唯一约束 |
| AI 提取 | 非幂等；客户端避免重复点击，服务端限流 |

- 网络超时后的重试：只对 GET、幂等 POST（ingest / refresh）自动重试。
- 重试退避：1s、2s、4s，最多 3 次；401 先刷新再重放一次。
- 服务端对重复请求返回成功，不返回 409，除非请求体与已存记录冲突（`IDEMPOTENCY_CONFLICT`）。

---

## 7. 接口总览

| 方法 | 路径 | 说明 | 阶段 |
| --- | --- | --- | --- |
| POST | `/auth/register` | 注册 | P0 |
| POST | `/auth/login` | 登录 | P0 |
| POST | `/auth/refresh` | 刷新令牌 | P0 |
| POST | `/auth/logout` | 退出登录 | P0 |
| GET | `/auth/me` | 当前用户 | P0 |
| POST | `/ai/conversations` | 创建会话 | P0 |
| GET | `/ai/conversations` | 会话列表 | P0 |
| GET | `/ai/conversations/{id}` | 会话详情 | P0 |
| GET | `/ai/conversations/{id}/messages` | 会话消息 | P0 |
| POST | `/ai/conversations/{id}/messages` | 发送消息（同步回复） | P0 |
| POST | `/ai/extractions/tasks` | 从消息提取任务 | P0 |
| GET | `/messages` | 消息列表 | P0 |
| GET | `/messages/{id}` | 消息详情 | P0 |
| POST | `/messages/ingest` | 上报通知/分享（批量） | P0 |
| POST | `/messages/sync` | 触发平台增量同步 | P1 |
| GET | `/messages/sync/{sync_id}` | 同步状态 | P1 |
| GET | `/tasks` | 任务列表 | P0 |
| POST | `/tasks` | 创建任务 | P0 |
| GET | `/tasks/{id}` | 任务详情 | P0 |
| PATCH | `/tasks/{id}` | 修改任务 | P0 |
| DELETE | `/tasks/{id}` | 删除任务（软删） | P0 |
| POST | `/tasks/{id}/complete` | 完成任务 | P0 |
| POST | `/tasks/{id}/confirm` | 确认 AI 建议任务 | P0 |
| POST | `/tasks/confirm` | 批量确认 | P1 |
| GET | `/memories` | 记忆列表 | P0 |
| POST | `/memories` | 新增记忆 | P0 |
| PATCH | `/memories/{id}` | 修改记忆 | P0 |
| DELETE | `/memories/{id}` | 删除记忆 | P0 |
| GET | `/integrations/connections` | 平台连接列表 | P0（骨架） |
| POST | `/integrations/connections` | 新增连接 | P0（骨架） |
| PATCH | `/integrations/connections/{id}` | 更新连接 | P1 |
| DELETE | `/integrations/connections/{id}` | 删除连接 | P1 |
| POST | `/integrations/connections/{id}/test` | 测试连接 | P0（骨架） |

---

## 8. 认证接口

### 8.1 注册

`POST /auth/register`

请求：

```json
{
  "email": "alice@example.com",
  "password": "a-strong-password",
  "display_name": "Alice",
  "timezone": "Asia/Shanghai"
}
```

规则：

- `email` 必填，合法邮箱，全局唯一（大小写不敏感）。
- `password` 8–128 字符，不得与邮箱相同。
- `display_name` 可选，1–50 字符，默认取邮箱前缀。
- `timezone` 可选，默认 `Asia/Shanghai`，必须是有效 IANA 时区。

响应 `201`：

```json
{
  "user": {
    "id": 1,
    "email": "alice@example.com",
    "display_name": "Alice",
    "timezone": "Asia/Shanghai",
    "created_at": "2026-12-10T08:00:00Z"
  },
  "access": "<jwt>",
  "refresh": "<jwt>",
  "token_type": "Bearer",
  "expires_in": 1800
}
```

错误：`400 VALIDATION_ERROR`（邮箱已存在、密码过短等）。

> 注册开放策略为 MVP 默认；是否改为邀请制/手机号注册见路线图“待确认”。

### 8.2 登录

`POST /auth/login`

```json
{
  "email": "alice@example.com",
  "password": "a-strong-password"
}
```

响应 `200`：

```json
{
  "access": "<jwt>",
  "refresh": "<jwt>",
  "token_type": "Bearer",
  "expires_in": 1800
}
```

错误：`401 AUTH_INVALID_CREDENTIALS`（邮箱不存在或密码错误使用同一响应）。

限流：同一 IP 每分钟 5 次。

### 8.3 刷新

`POST /auth/refresh`

```json
{ "refresh": "<jwt>" }
```

响应 `200`：

```json
{
  "access": "<new-jwt>",
  "refresh": "<new-jwt>",
  "token_type": "Bearer",
  "expires_in": 1800
}
```

错误：`401 AUTH_TOKEN_INVALID`。旧 refresh 不可再次使用。

### 8.4 退出

`POST /auth/logout`

```json
{ "refresh": "<jwt>" }
```

响应 `204`。重复退出、refresh 已过期或无效时同样返回 `204`（幂等，不泄露令牌状态）。服务端只吊销该 refresh 对应的会话。

### 8.5 当前用户

`GET /auth/me`

响应 `200`：

```json
{
  "id": 1,
  "email": "alice@example.com",
  "display_name": "Alice",
  "timezone": "Asia/Shanghai",
  "created_at": "2026-12-10T08:00:00Z"
}
```

---

## 9. AI 对话接口

### 9.1 创建会话

`POST /ai/conversations`

```json
{ "title": "周报整理" }
```

- `title` 可选，1–200 字符；省略时服务端命名为“新对话”。
- `model` 由服务端配置决定，客户端不可指定。

响应 `201`：

```json
{
  "id": 22,
  "title": "周报整理",
  "model": "deepseek-chat",
  "status": "active",
  "last_message_at": null,
  "created_at": "2026-12-10T09:00:00Z",
  "updated_at": "2026-12-10T09:00:00Z"
}
```

### 9.2 会话列表

`GET /ai/conversations?page=1&page_size=20&ordering=-last_message_at`

响应 `200`：分页对象，`results` 为会话对象（字段同上）。

### 9.3 会话详情

`GET /ai/conversations/{id}` → `200` 会话对象；不存在/不属于当前用户 → `404 CONVERSATION_NOT_FOUND`。

### 9.4 会话消息列表

`GET /ai/conversations/{id}/messages?page=1&page_size=50&ordering=created_at`

响应 `200`：

```json
{
  "count": 2,
  "next": null,
  "previous": null,
  "results": [
    {
      "id": 501,
      "role": "user",
      "content": "帮我总结今天的消息",
      "model": null,
      "usage": null,
      "created_at": "2026-12-10T09:01:00Z"
    },
    {
      "id": 502,
      "role": "assistant",
      "content": "今天共有 8 条重要消息……",
      "model": "deepseek-chat",
      "usage": {
        "prompt_tokens": 1200,
        "completion_tokens": 300,
        "total_tokens": 1500
      },
      "created_at": "2026-12-10T09:01:05Z"
    }
  ]
}
```

> 默认按时间正序，客户端直接渲染。历史很多时由客户端按需加载更早页。

### 9.5 发送消息（同步回复）

`POST /ai/conversations/{id}/messages`

```json
{
  "content": "帮我总结今天的消息",
  "client_message_id": "6f1c2a9e-3b7d-4c2a-9f0e-1a2b3c4d5e6f"
}
```

规则：

- `content` 必填，1–4,000 字符。
- `client_message_id` 可选 UUID；用于客户端重试幂等（同一会话内唯一）。
- 历史由服务端维护，客户端**不得**上传完整对话历史。
- 服务端超时 60 秒；网关超时应大于 75 秒。
- 限流：每用户每分钟 30 次；超过返回 `429 RATE_LIMITED`。
- 配额：默认每用户每日 100 次 AI 请求，超过 `429 AI_QUOTA_EXCEEDED`。

响应 `201`：

```json
{
  "user_message": {
    "id": 501,
    "role": "user",
    "content": "帮我总结今天的消息",
    "model": null,
    "usage": null,
    "created_at": "2026-12-10T09:01:00Z"
  },
  "assistant_message": {
    "id": 502,
    "role": "assistant",
    "content": "今天共有 8 条重要消息……",
    "model": "deepseek-chat",
    "usage": {
      "prompt_tokens": 1200,
      "completion_tokens": 300,
      "total_tokens": 1500
    },
    "created_at": "2026-12-10T09:01:05Z"
  },
  "conversation": {
    "id": 22,
    "last_message_at": "2026-12-10T09:01:05Z",
    "updated_at": "2026-12-10T09:01:05Z"
  }
}
```

错误：

- `404 CONVERSATION_NOT_FOUND`
- `422 AI_OUTPUT_INVALID`：模型输出为空/不合规，用户消息已保存，可重试
- `502 AI_UPSTREAM_ERROR` / `504 AI_TIMEOUT`
- `429 AI_QUOTA_EXCEEDED` / `RATE_LIMITED`

> 流式输出（SSE）为 P1，接口形态届时另行定义，不改变现有同步接口的语义。

### 9.6 任务提取

`POST /ai/extractions/tasks`

```json
{
  "message_ids": [1024, 1025]
}
```

规则：

- `message_ids` 1–10 个，必须全部属于当前用户，否则 `404 MESSAGE_NOT_FOUND`。
- 仅处理 `content_type=text` 且有正文的消息。
- 同步执行（受模型超时限制）；结果默认持久化为 `suggested` 任务。
- 不自动执行任何任务；用户必须调用确认接口。

响应 `200`：

```json
{
  "tasks": [
    {
      "id": 300,
      "title": "准备评审材料",
      "description": "明天上午 10 点项目评审",
      "status": "suggested",
      "priority": "high",
      "due_at": "2026-12-11T02:00:00Z",
      "source": "ai_extraction",
      "source_message_id": 1024,
      "ai_generated": true,
      "confidence": 0.82,
      "completed_at": null,
      "created_at": "2026-12-10T09:05:00Z",
      "updated_at": "2026-12-10T09:05:00Z"
    }
  ],
  "model": "deepseek-chat",
  "usage": {
    "prompt_tokens": 800,
    "completion_tokens": 120,
    "total_tokens": 920
  },
  "skipped_message_ids": []
}
```

无任务可提取时返回 `tasks: []`（200），不是错误。

错误：`422 AI_OUTPUT_INVALID`（模型输出无法修复）、`502/504`、`429`。

---

## 10. 消息接口

### 10.1 消息列表

`GET /messages?page=1&page_size=20&source=android_notification&ai_status=processed&since=2026-12-10T00:00:00Z&before=2026-12-11T00:00:00Z&search=评审&ordering=-received_at`

筛选参数：

| 参数 | 说明 |
| --- | --- |
| `source` | 单一来源枚举 |
| `app_package` | 精确匹配 |
| `ai_status` | 单一状态 |
| `since` | `received_at >= since` |
| `before` | `received_at < before` |
| `search` | 标题/发送者/正文包含（不区分大小写） |
| `ordering` | `received_at` / `-received_at` / `created_at` / `-created_at`，默认 `-received_at` |

响应 `200`：

```json
{
  "count": 2,
  "next": null,
  "previous": null,
  "results": [
    {
      "id": 1024,
      "source": "android_notification",
      "app_package": "com.alibaba.android.rimet",
      "app_name": "钉钉",
      "sender_name": "张三",
      "conversation_title": "项目群",
      "content": "明天上午 10 点项目评审，请准备材料",
      "content_type": "text",
      "received_at": "2026-12-10T09:31:00Z",
      "ai_status": "processed",
      "created_at": "2026-12-10T09:31:20Z"
    },
    {
      "id": 1023,
      "source": "android_share",
      "app_package": null,
      "app_name": "浏览器",
      "sender_name": null,
      "conversation_title": null,
      "content": "https://example.com/article",
      "content_type": "text",
      "received_at": "2026-12-10T08:10:00Z",
      "ai_status": "pending",
      "created_at": "2026-12-10T08:10:05Z"
    }
  ]
}
```

### 10.2 消息详情

`GET /messages/{id}`

响应 `200`：列表对象字段 + `metadata`（白名单后的原始字段，可能为空对象）。

```json
{
  "id": 1024,
  "source": "android_notification",
  "app_package": "com.alibaba.android.rimet",
  "app_name": "钉钉",
  "sender_name": "张三",
  "conversation_title": "项目群",
  "content": "明天上午 10 点项目评审，请准备材料",
  "content_type": "text",
  "received_at": "2026-12-10T09:31:00Z",
  "ai_status": "processed",
  "metadata": {
    "notification_key": "0|com.alibaba.android.rimet|123|10001"
  },
  "created_at": "2026-12-10T09:31:20Z"
}
```

不存在/不属于当前用户 → `404 MESSAGE_NOT_FOUND`。

### 10.3 消息上报（通知与分享）

`POST /messages/ingest`

统一接收 Android 通知与系统分享。请求：

```json
{
  "source": "android_notification",
  "items": [
    {
      "client_message_id": "6f1c2a9e-3b7d-4c2a-9f0e-1a2b3c4d5e6f",
      "external_id": "android:com.alibaba.android.rimet:0|...|123|10001",
      "app_package": "com.alibaba.android.rimet",
      "app_name": "钉钉",
      "sender_name": "张三",
      "conversation_title": "项目群",
      "content": "明天上午 10 点项目评审，请准备材料",
      "content_type": "text",
      "received_at": "2026-12-10T09:31:00Z",
      "metadata": {
        "notification_key": "0|com.alibaba.android.rimet|123|10001"
      }
    }
  ]
}
```

系统分享示例：

```json
{
  "source": "android_share",
  "items": [
    {
      "client_message_id": "a1b2c3d4-e5f6-4a7b-8c9d-0e1f2a3b4c5d",
      "app_name": "浏览器",
      "content": "https://example.com/article",
      "content_type": "text",
      "received_at": "2026-12-10T08:10:00Z",
      "metadata": {
        "shared_from": "com.android.chrome"
      }
    }
  ]
}
```

规则：

- `source` 只能是 `android_notification` 或 `android_share`；其他来源返回 `400 VALIDATION_ERROR`。
- `items` 1–100 条；单条 `content` 1–20,000 字符；`metadata` 最多 20 个键，值只能是字符串/数字/布尔。
- `client_message_id` 必填 UUID，用于幂等。
- `external_id` 可选但强烈建议：用于跨重试/跨设备去重；缺失时服务端用 `dedup_hash` 辅助判重。
- `content_type` 可选，默认 `text`；MVP 只接受 `text`，其他值该条 `rejected`。
- `received_at` 必填；服务端不相信客户端“现在”的隐含时间，但允许历史时间。
- 首次出现某来源时，服务端自动创建默认 `message_sources` 记录（按用户 + kind + 固定名称），客户端无需先建来源。
- 服务端只保存白名单 metadata 键；其余丢弃，不报错。
- 单条失败不影响其他条目；整体仍然 `200`。

响应 `200`：

```json
{
  "accepted": 1,
  "duplicates": 0,
  "rejected": 0,
  "results": [
    {
      "client_message_id": "6f1c2a9e-3b7d-4c2a-9f0e-1a2b3c4d5e6f",
      "id": 1024,
      "status": "created",
      "error_code": null
    }
  ]
}
```

逐条 `status`：

| 值 | 含义 |
| --- | --- |
| `created` | 新建成功 |
| `duplicate` | 已存在，返回原 `id` |
| `rejected` | 该条无效，`id` 为 null，附 `error_code` |

常见逐条错误：`CONTENT_TOO_LONG`、`INVALID_RECEIVED_AT`、`UNSUPPORTED_SOURCE`、`IDEMPOTENCY_CONFLICT`。

> 触发 AI 分析：服务端在入库后异步执行，不阻塞响应。客户端不轮询单条消息，刷新列表即可。

### 10.4 触发平台同步（P1）

`POST /messages/sync`

```json
{
  "source": "dingtalk",
  "connection_id": 3,
  "mode": "incremental"
}
```

- `source` 只能是 `dingtalk` / `feishu`；`mode` MVP 只支持 `incremental`。
- `source` 必须与连接的 `platform` 一致，否则 `VALIDATION_ERROR`。
- 连接必须属于当前用户且状态 `active`，否则 `409 PLATFORM_NOT_CONNECTED`。
- 返回 `202`，实际执行异步。

```json
{
  "sync_id": 77,
  "source": "dingtalk",
  "status": "queued",
  "created_at": "2026-12-10T10:00:00Z"
}
```

### 10.5 同步状态（P1）

`GET /messages/sync/{sync_id}`

```json
{
  "id": 77,
  "source": "dingtalk",
  "status": "succeeded",
  "counts": {
    "fetched": 10,
    "created": 8,
    "duplicates": 2
  },
  "started_at": "2026-12-10T10:00:01Z",
  "finished_at": "2026-12-10T10:00:08Z",
  "error": null
}
```

失败时 `status=failed`，`error` 为 `{"code": "PLATFORM_API_ERROR", "message": "..."}`。

---

## 11. 任务接口

### 11.1 任务对象

```json
{
  "id": 300,
  "title": "准备评审材料",
  "description": "明天上午 10 点项目评审",
  "status": "todo",
  "priority": "high",
  "due_at": "2026-12-11T02:00:00Z",
  "source": "ai_extraction",
  "source_message_id": 1024,
  "ai_generated": true,
  "confidence": 0.82,
  "completed_at": null,
  "created_at": "2026-12-10T09:05:00Z",
  "updated_at": "2026-12-10T09:06:00Z"
}
```

### 11.2 状态机

```mermaid
stateDiagram-v2
  [*] --> suggested: AI 提取
  [*] --> todo: 手动创建
  suggested --> todo: 用户确认
  suggested --> cancelled: 拒绝（PATCH status=cancelled）
  todo --> doing: 开始
  doing --> todo: 暂停
  todo --> done: 完成
  doing --> done: 完成
  todo --> cancelled: 取消
  doing --> cancelled: 取消
  done --> todo: 重新打开（P1）
  cancelled --> todo: 恢复（P1）
```

MVP 允许的操作：

- `suggested` → `todo`（`/confirm`）
- `todo` / `doing` → `done`（`/complete`）
- `todo` / `doing` → `cancelled`（PATCH status）
- 普通字段编辑：`title` / `description` / `priority` / `due_at`
- 非法转换 → `409 TASK_STATE_INVALID`

### 11.3 任务列表

`GET /tasks?status=todo&priority=high&due_before=2026-12-12T00:00:00Z&source_message_id=1024&search=评审&ordering=due_at&page=1&page_size=20`

| 参数 | 说明 |
| --- | --- |
| `status` | 单一状态 |
| `priority` | 单一优先级 |
| `due_before` | `due_at < value`，不含 null |
| `due_after` | `due_at >= value`，不含 null |
| `source_message_id` | 来源消息 |
| `search` | 标题/描述包含 |
| `ordering` | `due_at` / `-due_at` / `created_at` / `-created_at` / `updated_at` / `-updated_at`，默认 `-updated_at` |

响应 `200`：分页对象，`results` 为任务对象。

### 11.4 创建任务

`POST /tasks`

```json
{
  "title": "提交周报",
  "description": "本周工作总结",
  "priority": "medium",
  "due_at": "2026-12-11T10:00:00Z",
  "source_message_id": 1024,
  "client_request_id": "b7e2c1d0-4a3f-4e5d-8c9b-0a1f2e3d4c5b"
}
```

规则：

- `title` 必填 1–200 字符；`description` 可选 ≤ 5,000 字符。
- `priority` 默认 `medium`；`due_at` 可选，过去时间允许但客户端应提示。
- `source_message_id` 可选，必须属于当前用户，否则 `404 MESSAGE_NOT_FOUND`。
- `client_request_id` 可选 UUID；重复请求返回 `200` + 原任务，首次返回 `201`。
- 手动创建的任务 `status=todo`、`source=manual`、`ai_generated=false`。

### 11.5 任务详情

`GET /tasks/{id}` → `200` 任务对象；否则 `404 TASK_NOT_FOUND`。

### 11.6 修改任务

`PATCH /tasks/{id}`

```json
{
  "title": "提交周报（最终版）",
  "priority": "high",
  "due_at": null
}
```

规则：

- 只传需要修改的字段；省略 = 不变；显式 `null` = 清空（仅允许可空字段）。
- 允许修改：`title`、`description`、`priority`、`due_at`。
- `status` 仅允许这些转换：`todo → doing`（开始）、`doing → todo`（暂停）、`todo/doing/suggested → cancelled`。
- `suggested → todo` 必须走 `/confirm`；`done` 必须走 `/complete`；其余状态转换返回 `409 TASK_STATE_INVALID`。
- 不能修改 `id`、`source`、`ai_generated`、`created_at`。

响应 `200` 更新后的任务对象。

### 11.7 完成任务

`POST /tasks/{id}/complete`（无请求体）

响应 `200`：

```json
{
  "id": 300,
  "status": "done",
  "completed_at": "2026-12-10T12:00:00Z",
  "updated_at": "2026-12-10T12:00:00Z"
}
```

> 实际响应返回完整任务对象；上例仅突出变化字段。

幂等：已完成任务再次调用返回 `200`，`completed_at` 不变。

### 11.8 确认 AI 建议任务

`POST /tasks/{id}/confirm`（无请求体）

- 仅 `suggested` 允许；成功 → `status=todo`，返回完整任务。
- 非 `suggested` → `409 TASK_STATE_INVALID`。
- 幂等：已是 `todo` 且 `ai_generated=true` 返回 `200`（视为已确认），其他状态报错。

### 11.9 批量确认（P1）

`POST /tasks/confirm`

```json
{ "task_ids": [300, 301, 302] }
```

响应 `200`：

```json
{
  "results": [
    { "id": 300, "status": "todo", "error_code": null },
    { "id": 301, "status": "suggested", "error_code": "TASK_STATE_INVALID" },
    { "id": 302, "status": "todo", "error_code": null }
  ]
}
```

不存在或不属于当前用户的 id 返回 `error_code: "TASK_NOT_FOUND"`，不泄露是否存在。

### 11.10 删除任务

`DELETE /tasks/{id}` → `204`，软删除。重复删除返回 `204`（幂等）。

---

## 12. 记忆接口

### 12.1 记忆对象

```json
{
  "id": 9,
  "type": "preference",
  "content": "喜欢在上午处理深度工作",
  "status": "active",
  "confidence": 0.9,
  "source_message_id": null,
  "last_used_at": null,
  "created_at": "2026-12-10T09:00:00Z",
  "updated_at": "2026-12-10T09:00:00Z"
}
```

### 12.2 记忆列表

`GET /memories?type=preference&status=active&search=上午&page=1&page_size=20`

| 参数 | 说明 |
| --- | --- |
| `type` | 单一类型 |
| `status` | `active` / `archived`，默认全部 |
| `search` | 内容包含 |
| `ordering` | `-updated_at`（默认）/ `created_at` / `last_used_at` |

响应 `200`：分页对象。

### 12.3 新增记忆

`POST /memories`

```json
{
  "type": "preference",
  "content": "喜欢在上午处理深度工作",
  "source_message_id": 1024
}
```

规则：

- `content` 1–1,000 字符；规范化后计算 `memory_hash` 去重。
- 重复内容返回 `200` + 已有记忆；首次 `201`。
- `source_message_id` 可选，必须属于当前用户。
- `confidence` 由服务端设置（手动添加默认 1.0），客户端不可指定。
- 禁止存储密码、密钥、完整证件号等敏感信息；服务端做基本模式检测并拒绝。

### 12.4 修改记忆

`PATCH /memories/{id}`

```json
{
  "content": "偏好上午处理深度工作",
  "status": "archived"
}
```

- 允许：`content`、`type`、`status`。
- 修改 `content` 重新计算 hash，可能与其他记忆冲突 → `409 CONFLICT`。
- 响应 `200` 完整对象。

### 12.5 删除记忆

`DELETE /memories/{id}` → `204`，软删除。重复删除 `204`。

---

## 13. 平台连接接口（骨架）

### 13.1 连接列表

`GET /integrations/connections`

```json
{
  "count": 1,
  "next": null,
  "previous": null,
  "results": [
    {
      "id": 3,
      "platform": "feishu",
      "display_name": "工作飞书",
      "status": "active",
      "external_account_id": "ou_xxx",
      "last_verified_at": "2026-12-10T10:30:00Z",
      "created_at": "2026-12-10T10:00:00Z",
      "updated_at": "2026-12-10T10:30:00Z"
    }
  ]
}
```

**永不返回凭证。**

### 13.2 新增连接

`POST /integrations/connections`

```json
{
  "platform": "feishu",
  "display_name": "工作飞书",
  "credentials": {
    "app_id": "cli_xxx",
    "app_secret": "<secret>"
  }
}
```

- `credentials` 结构因平台而异，写入后加密保存，响应不回显。
- 服务端只做格式校验；真实有效性由 `/test` 验证。
- 响应 `201` 为连接对象（同列表项）。

### 13.3 更新连接（P1）

`PATCH /integrations/connections/{id}`，允许更新 `display_name`、`credentials`（重新加密）、`status=revoked`。

### 13.4 删除连接（P1）

`DELETE /integrations/connections/{id}` → `204`，吊销并软删除；历史消息保留。

### 13.5 测试连接

`POST /integrations/connections/{id}/test`（无请求体）

响应 `200`：

```json
{
  "status": "active",
  "checked_at": "2026-12-10T10:30:00Z",
  "message": "连接正常"
}
```

失败：`400 PLATFORM_AUTH_FAILED` 或 `502 PLATFORM_API_ERROR`，连接状态更新为 `error`。

---

## 14. 完整端到端示例：通知上报

### 请求

```http
POST /api/v1/messages/ingest HTTP/1.1
Host: api.mindflow.example.com
Authorization: Bearer eyJhbGciOi...
Content-Type: application/json
X-Request-Id: req_android_6f1c2a9e

{
  "source": "android_notification",
  "items": [
    {
      "client_message_id": "6f1c2a9e-3b7d-4c2a-9f0e-1a2b3c4d5e6f",
      "external_id": "android:com.alibaba.android.rimet:0|com.alibaba.android.rimet|123|10001",
      "app_package": "com.alibaba.android.rimet",
      "app_name": "钉钉",
      "sender_name": "张三",
      "conversation_title": "项目群",
      "content": "明天上午 10 点项目评审，请准备材料",
      "content_type": "text",
      "received_at": "2026-12-10T09:31:00Z",
      "metadata": {
        "notification_key": "0|com.alibaba.android.rimet|123|10001"
      }
    }
  ]
}
```

### 成功响应

```http
HTTP/1.1 200 OK
Content-Type: application/json
X-Request-Id: req_android_6f1c2a9e
```

```json
{
  "accepted": 1,
  "duplicates": 0,
  "rejected": 0,
  "results": [
    {
      "client_message_id": "6f1c2a9e-3b7d-4c2a-9f0e-1a2b3c4d5e6f",
      "id": 1024,
      "status": "created",
      "error_code": null
    }
  ]
}
```

### 重复上报

同一 `client_message_id` 再次提交：

```json
{
  "accepted": 0,
  "duplicates": 1,
  "rejected": 0,
  "results": [
    {
      "client_message_id": "6f1c2a9e-3b7d-4c2a-9f0e-1a2b3c4d5e6f",
      "id": 1024,
      "status": "duplicate",
      "error_code": null
    }
  ]
}
```

### 认证失败

```http
HTTP/1.1 401 Unauthorized
```

```json
{
  "error": {
    "code": "AUTH_TOKEN_EXPIRED",
    "message": "登录状态已过期，请刷新令牌",
    "details": null,
    "request_id": "req_01J9Z3K4T5M6N7P8Q9R0S1T2V3"
  }
}
```

### 参数错误

```http
HTTP/1.1 400 Bad Request
```

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "请求参数不合法",
    "details": {
      "items": ["至少提交 1 条，最多 100 条"],
      "source": ["source 必须是 android_notification 或 android_share"]
    },
    "request_id": "req_01J9Z3K4T5M6N7P8Q9R0S1T2V4"
  }
}
```

---

## 15. 文件上传（P1）

MVP 只支持文本分享。引入图片/文件时遵循：

- `multipart/form-data`，字段名 `file`，附加 `source`。
- 单文件 ≤ 10 MB；类型白名单 `image/jpeg`、`image/png`、`application/pdf`。
- 服务端校验真实文件头，不信任 `Content-Type` 和扩展名。
- 文件存对象存储或受控目录，不存数据库 BLOB；数据库只存元数据。
- 下载使用带签名的临时 URL，有效期 ≤ 15 分钟。
- 上传接口独立定义，不复用 `messages/ingest` 的 JSON 结构。

---

## 16. 契约协作与 Mock

1. **契约先行**：先改本文件，再实现后端、Android、测试。
2. **Mock**：Android 可用 Fake Repository 返回本文件示例 JSON，不必等待后端；后端用同一示例做接口测试。
3. **OpenAPI**：`drf-spectacular` 生成 `docs/api/openapi.yaml`（已生成）；后续接入 CI 校验“代码与生成文件无差异”。
4. **变更通知**：契约 PR 必须标记 `api`，描述兼容性影响，并同步模块文档。
5. **契约测试**：后端对每个示例响应做序列化断言；Android 对 DTO 做反序列化测试，使用同一份 fixture。

### 契约变更检查清单

- [ ] 是否新增/删除/重命名字段？
- [ ] 是否改变必填性、类型、枚举或语义？
- [ ] 是否影响旧版 App？如何兼容？
- [ ] 错误码是否新增并登记？
- [ ] 数据库是否需要同步变更？
- [ ] Android DTO、Repository、UI 是否同步？
- [ ] 示例 JSON 是否更新？
- [ ] 模块文档与路线图是否更新？
