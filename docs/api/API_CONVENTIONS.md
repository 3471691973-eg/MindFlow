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
POST /api/v1/auth/register/
POST /api/v1/auth/login/
POST /api/v1/auth/token/refresh/
POST /api/v1/auth/logout/     # 仅凭请求体中的 refresh 吊销，不要求 access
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
| `AUTH_INVALID_CREDENTIALS` | 401 | 用户名或密码错误 | 提示，不区分具体原因 |
| `AUTH_PERMISSION_DENIED` | 403 | 无权访问 | 提示无权限 |
| `USER_NOT_FOUND` | 404 | 用户不存在 | — |
| `CONVERSATION_NOT_FOUND` | 404 | 会话不存在或不属于当前用户 | 返回列表 |
| `MESSAGE_NOT_FOUND` | 404 | 消息不存在或不属于当前用户 | 返回列表 |
| `TASK_NOT_FOUND` | 404 | 任务不存在或不属于当前用户 | 返回列表 |
| `MEMORY_NOT_FOUND` | 404 | 记忆不存在或不属于当前用户 | 返回列表 |
| `CANDIDATE_NOT_FOUND` | 404 | 候选不存在或不属于当前用户 | 返回候选列表 |
| `CONNECTION_NOT_FOUND` | 404 | 平台连接不存在 | 返回列表 |
| `SYNC_NOT_FOUND` | 404 | 同步记录不存在 | — |
| `CONFLICT` | 409 | 唯一约束冲突（非幂等场景） | 提示并刷新 |
| `TASK_STATE_INVALID` | 409 | 任务状态不允许该操作 | 刷新任务 |
| `PROJECT_NOT_FOUND` | 404 | 项目不存在或不属于当前用户 | 返回项目列表 |
| `ANALYSIS_RUN_NOT_FOUND` | 404 | 分析任务不存在或不属于当前用户 | 刷新分析记录 |
| `ANALYSIS_RUN_STATE_INVALID` | 409 | 分析任务状态不允许该操作（如重试进行中/已成功任务） | 刷新状态 |
| `AI_INSIGHT_NOT_FOUND` | 404 | AI 洞察不存在或不属于当前用户 | 返回工作台 |
| `TASK_CANDIDATE_NOT_FOUND` | 404 | 任务候选不存在或不属于当前用户 | 返回候选列表 |
| `TASK_CANDIDATE_STATE_INVALID` | 409 | 任务候选状态不允许该操作 | 刷新候选 |
| `AUTHORIZATION_NOT_FOUND` | 404 | 会话授权不存在或不属于当前用户 | 返回会话授权列表 |
| `CONVERSATION_UNAUTHORIZED` | 200 item rejected / 403 | 会话未授权上传（ingest 单条 `status=rejected, error_code=CONVERSATION_UNAUTHORIZED`）或未授权触发分析 | 先授权会话并开启对应权限 |
| `CONVERSATION_PERMISSION_DENIED` | 403 | 会话未授权/暂停/撤销/不可用，或缺少对应层权限 | 引导用户授权/开启采集或上传或 AI 权限 |
| `CONVERSATION_STATE_INVALID` | 409 | 会话授权状态不允许该操作（如未授权时暂停/修改权限） | 刷新会话授权 |
| `MEMORY_DISABLED` | 409 | 记忆已关闭 | 切换 normal |
| `MEMORY_READONLY` | 409 | 记忆只读 | 切换 normal |
| `MEMORY_DUPLICATE` | 409 | 已存在相同/近似记忆 | 修改原记忆 |
| `MEMORY_LIMIT_REACHED` | 409 | 有效记忆数量达上限 | 合并/归档 |
| `MEMORY_SENSITIVE_REJECTED` | 422 | 敏感信息禁止写入 | 不重试 |
| `MEMORY_STATE_INVALID` | 409 | 记忆状态不允许该操作 | 刷新 |
| `MEMORY_DREAMING_RUNNING` | 409 | 该用户已有 Dreaming 在排队/运行 | 稍后查询状态 |
| `MEMORY_DREAMING_DISABLED` | 409 | 该用户 Dreaming 已关闭 | 在设置中开启 |
| `MEMORY_DREAMING_NOT_FOUND` | 404 | Dreaming 记录不存在或不属于当前用户 | 返回列表 |
| `MEMORY_OPERATION_FAILED` | 500 | 记忆操作执行失败（Worker 内部） | 查看审计/重试 |
| `IDEMPOTENCY_CONFLICT` | 409 | 相同幂等键但请求体不同 | 视为客户端 bug，上报 |
| `RATE_LIMITED` | 429 | 触发限流 | 按 `Retry-After` 退避 |
| `AI_QUOTA_EXCEEDED` | 429 | 用户 AI 配额用尽 | 提示次日/联系管理员 |
| `AI_CONFIGURATION_ERROR` | 503 | 未配置模型密钥/provider 不可用 | 提示服务端配置 |
| `AI_UPSTREAM_ERROR` | 502 | 模型服务错误 | 可重试 |
| `AI_UPSTREAM_RATE_LIMITED` | 429 | 上游模型限流 | 按 `Retry-After` 退避 |
| `AI_TIMEOUT` | 504 | 模型调用超时 | 可重试 |
| `AI_EMPTY_RESPONSE` | 422 | 模型返回为空 | 可重试 |
| `AI_OUTPUT_INVALID` | 422 | 模型输出未通过校验 | 提示重新提取 |
| `AI_CONTEXT_TOO_LARGE` | 400 | 上下文超出预算 | 缩短当前消息 |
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
| 记忆分类 `category` | `identity` / `study` / `goals` / `preference` / `people` / `constraint` / `stack` / `project` |
| 记忆状态 `status` | `active` / `archived` / `superseded` / `expired` |
| 记忆模式 `mode` | `normal` / `readonly` / `off` |
| AI 消息状态 `status` | `pending` / `completed` / `failed` |
| 候选状态 `status` | `pending` / `confirmed` / `rejected` |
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
| POST | `/auth/register/` | 注册 | P0 |
| POST | `/auth/login/` | 登录 | P0 |
| POST | `/auth/token/refresh/` | 刷新令牌 | P0 |
| POST | `/auth/logout/` | 退出登录 | P0 |
| GET | `/auth/me/` | 当前用户 | P0 |
| POST | `/ai/conversations/` | 创建会话 | P0 |
| GET | `/ai/conversations/` | 会话列表 | P0 |
| GET | `/ai/conversations/{id}/` | 会话详情 | P0 |
| PATCH | `/ai/conversations/{id}/` | 修改标题 | P0 |
| DELETE | `/ai/conversations/{id}/` | 软删除会话 | P0 |
| GET | `/ai/conversations/{id}/messages/` | 会话消息 | P0 |
| POST | `/ai/conversations/{id}/messages/` | 发送消息（同步回复） | P0 |
| POST | `/ai/extractions/tasks/` | 从消息提取任务 | P1 |
| GET | `/messages/` | 消息列表 | P0（已实现） |
| GET | `/messages/{id}` | 消息详情 | P0（已实现） |
| POST | `/messages/ingest` | 上报通知/分享/DWS（批量） | P0（已实现） |
| POST | `/messages/sync-records` | 客户端同步记录 | P0（已实现） |
| GET | `/messages/sync-records/{id}` | 同步记录详情 | P0（已实现） |
| GET | `/messages/insights` | AI 消息候选（任务/重要/记忆/项目） | P0（已实现） |
| GET/POST | `/messages/analysis-runs` | M7 分析任务列表 / 触发 | M7（已实现） |
| GET | `/messages/analysis-runs/{id}` | M7 分析任务详情 | M7（已实现） |
| POST | `/messages/analysis-runs/{id}/retry` | 重试失败分析任务 | M7（已实现） |
| GET | `/messages/analysis-status` | 指定会话分析状态 | M7（已实现） |
| GET | `/messages/analysis-contexts` | 会话上下文/分析开关列表 | M7（已实现） |
| GET/PATCH | `/messages/analysis-contexts/{id}` | 上下文详情 / 开启或排除会话分析 | M7（已实现） |
| GET | `/messages/intelligence/overview` | 智能工作台今日摘要/重要信息/风险/候选/项目/分析记录 | M7（已实现） |
| GET | `/messages/intelligence/insights` | 上下文级 AI 洞察列表 | M7（已实现） |
| GET | `/messages/intelligence/insights/{id}` | AI 洞察详情（含证据与反馈） | M7（已实现） |
| GET | `/messages/intelligence/insights/{id}/evidence` | AI 洞察证据消息列表 | M7（已实现） |
| POST | `/messages/intelligence/insights/{id}/confirm\|ignore` | 确认/忽略 AI 洞察 | M7（已实现） |
| GET | `/messages/intelligence/project-feed` | 项目动态（洞察/候选/任务/证据） | M7（已实现） |
| GET | `/messages/task-candidates` | 任务候选列表 | M7（已实现） |
| GET/PATCH | `/messages/task-candidates/{id}` | 任务候选详情 / 修改待确认候选 | M7（已实现） |
| GET | `/messages/task-candidates/{id}/evidence` | 候选证据消息列表 | M7（已实现） |
| POST | `/messages/task-candidates/{id}/accept` | 采纳任务候选（可带修改字段） | M7（已实现） |
| POST | `/messages/task-candidates/{id}/ignore` | 忽略任务候选并抑制重复推荐 | M7（已实现） |
| GET | `/messages/feedback` | 用户采纳/修改/忽略反馈历史 | M7（已实现） |
| GET/POST | `/projects/` | 项目列表 / 创建 | M7（已实现） |
| GET/PATCH/DELETE | `/projects/{id}/` | 项目详情 / 修改 / 软删除 | M7（已实现） |
| POST | `/messages/insights/{id}/confirm` | 确认候选（生成任务或记忆） | P0（已实现） |
| POST | `/messages/insights/{id}/ignore` | 忽略候选 | P0（已实现） |
| POST | `/messages/sync` | 触发平台增量同步 | P1（未实现） |
| GET | `/messages/sync/{sync_id}` | 平台同步状态 | P1（未实现） |
| GET | `/tasks` | 任务列表 | P0 |
| POST | `/tasks` | 创建任务 | P0 |
| GET | `/tasks/{id}` | 任务详情 | P0 |
| PATCH | `/tasks/{id}` | 修改任务 | P0 |
| DELETE | `/tasks/{id}` | 删除任务（软删） | P0 |
| POST | `/tasks/{id}/complete` | 完成任务 | P0 |
| POST | `/tasks/{id}/confirm` | 确认 AI 建议任务 | P0 |
| POST | `/tasks/confirm` | 批量确认 | P1 |
| GET | `/memory/profile/` | 常驻 Profile | P0 |
| GET | `/memory/entries/` | 记忆列表 | P0 |
| POST | `/memory/entries/` | 新增记忆 | P0 |
| GET | `/memory/entries/{id}/` | 记忆详情 | P0 |
| PATCH | `/memory/entries/{id}/` | 修改记忆 | P0 |
| POST | `/memory/entries/{id}/archive/` | 归档记忆 | P0 |
| GET | `/memory/settings/` | 记忆模式 | P0 |
| PATCH | `/memory/settings/` | 修改记忆模式 | P0 |
| GET | `/memory/candidates/` | 候选列表 | P0 |
| PATCH | `/memory/candidates/{id}/` | 修改候选 | P0 |
| POST | `/memory/candidates/{id}/confirm/` | 确认候选 | P0 |
| POST | `/memory/candidates/{id}/reject/` | 拒绝候选 | P0 |
| POST | `/memory/forget/` | 遗忘操作 | P0 |
| GET | `/integrations/connections` | 平台连接列表 | P0（骨架） |
| POST | `/integrations/connections` | 新增连接 | P0（骨架） |
| PATCH | `/integrations/connections/{id}` | 更新连接 | P1 |
| DELETE | `/integrations/connections/{id}` | 删除连接 | P1 |
| POST | `/integrations/connections/{id}/test` | 测试连接 | P0（骨架） |

---

## 8. 认证接口

> M1 已实现。登录标识为 `username`；邮箱可选、唯一。用户名保存前统一转小写。

### 8.1 注册

`POST /api/v1/auth/register/`

```json
{
  "username": "alice",
  "email": "alice@example.com",
  "password": "StrongPass123!",
  "password_confirm": "StrongPass123!",
  "display_name": "Alice",
  "timezone": "Asia/Shanghai"
}
```

规则：

- `username` 必填，3–30 字符，唯一，保存前转小写。
- `email` 可选；提供时唯一、转小写。
- `password` 8–128 字符，经过 Django 密码校验器。
- `password_confirm` 必须与 `password` 一致。
- `display_name` 可选，默认使用 username。
- 客户端不能指定 `is_staff` / `is_superuser` 等权限字段。

响应 `201`：

```json
{
  "user": {
    "id": 1,
    "username": "alice",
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

错误：`400 VALIDATION_ERROR`（用户名/邮箱已存在、密码不一致、密码过弱等）。

### 8.2 登录

`POST /api/v1/auth/login/`

```json
{"username": "alice", "password": "StrongPass123!"}
```

响应 `200`：`user` + `access` + `refresh` + `token_type` + `expires_in`。

错误：`401 AUTH_INVALID_CREDENTIALS`（账号不存在或密码错误使用同一响应）。
限流：同一 IP 每分钟 5 次。

### 8.3 刷新

`POST /api/v1/auth/token/refresh/`

```json
{"refresh": "<jwt>"}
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

启用 refresh 轮换与黑名单；旧 refresh 再次使用返回 `401 AUTH_TOKEN_INVALID`。

### 8.4 退出

`POST /api/v1/auth/logout/`

```json
{"refresh": "<jwt>"}
```

响应 `204`，将 refresh 加入黑名单。无效/已过期 refresh 也返回 `204`（幂等）。
**Access Token 在过期前仍然有效**；服务端不会声称已即时撤销 access。

### 8.5 当前用户

`GET /api/v1/auth/me/`（需要 Bearer Token）

响应 `200`：当前用户的 `id`、`username`、`email`、`display_name`、`timezone`、`created_at`。

### 8.6 用户数据隔离

所有业务 API 只使用 JWT 对应的当前用户；不接受客户端传入的 `user_id` 作为身份依据。跨用户访问统一返回 404。

---

## 9. AI 对话接口

> M1 已实现同步（非流式）对话。所有接口需要 Bearer Token。

### 9.1 会话对象

```json
{
  "id": 22,
  "title": "周报整理",
  "model": "deepseek-chat",
  "status": "active",
  "last_message_at": "2026-12-10T09:01:05Z",
  "created_at": "2026-12-10T09:00:00Z",
  "updated_at": "2026-12-10T09:01:05Z"
}
```

### 9.2 创建会话

`POST /api/v1/ai/conversations/`

```json
{"title": "周报整理"}
```

`title` 可选；省略时为“新对话”。响应 `201` 会话对象。

### 9.3 会话列表

`GET /api/v1/ai/conversations/?page=1&page_size=20`

按最近更新时间排序，分页返回 `count/next/previous/results`。

### 9.4 会话详情 / 修改 / 删除

- `GET /api/v1/ai/conversations/{id}/`
- `PATCH /api/v1/ai/conversations/{id}/`，请求 `{"title": "新标题"}`
- `DELETE /api/v1/ai/conversations/{id}/`，软删除，返回 `204`

不存在或不属于当前用户 → `404 CONVERSATION_NOT_FOUND`。

### 9.5 消息历史

`GET /api/v1/ai/conversations/{id}/messages/?page=1&page_size=50`

按 `created_at,id` 正序分页。消息对象：

```json
{
  "id": 502,
  "role": "assistant",
  "content": "今天共有 8 条重要消息……",
  "status": "completed",
  "model": "deepseek-chat",
  "usage": {"prompt_tokens": 1200, "completion_tokens": 300, "total_tokens": 1500},
  "error_code": null,
  "created_at": "2026-12-10T09:01:05Z"
}
```

`status`：`pending` / `completed` / `failed`。

### 9.6 发送消息

`POST /api/v1/ai/conversations/{id}/messages/`

```json
{
  "content": "帮我整理今天需要完成的事情",
  "client_message_id": "6f1c2a9e-3b7d-4c2a-9f0e-1a2b3c4d5e6f"
}
```

规则：

- `content` 1–4,000 字符。
- `client_message_id` 可选 UUID；同一会话内唯一，用于网络重试幂等。
- 服务端保存用户消息后调用 DeepSeek；失败时用户消息保留，assistant 标记 `failed`，不伪造回复。
- 服务端使用 System Prompt + 当前用户 Profile + 相关记忆 + 最近历史；客户端不能覆盖人格或安全规则。
- 请求成功后 best-effort 提取记忆候选；候选不会自动进入正式记忆。
- 限流：每用户每分钟 30 次。

响应 `201`（新请求）或 `200`（幂等重复请求）：

```json
{
  "user_message": {"id": 501, "role": "user", "content": "...", "status": "completed", "usage": null, "created_at": "..."},
  "assistant_message": {"id": 502, "role": "assistant", "content": "...", "status": "completed", "usage": {...}, "created_at": "..."},
  "conversation": {"id": 22, "last_message_at": "...", "updated_at": "..."}
}
```

错误：

- `404 CONVERSATION_NOT_FOUND`
- `503 AI_CONFIGURATION_ERROR`（未配置 DeepSeek Key）
- `504 AI_TIMEOUT`
- `502 AI_UPSTREAM_ERROR`
- `429 AI_UPSTREAM_RATE_LIMITED`
- `422 AI_EMPTY_RESPONSE` / `AI_OUTPUT_INVALID`
- `400 AI_CONTEXT_TOO_LARGE`

失败响应的 `details` 包含 `conversation_id`、`user_message_id`、`assistant_message_id`、`retryable`；不包含模型密钥、内部堆栈或伪造回复。

> 第一版不做 SSE；流式输出列入后续版本。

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

### 10.3 消息上报（通知、分享与 DWS）

`POST /messages/ingest`

统一接收 Android 通知、系统分享与 DWS 钉钉消息。请求：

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

DWS 钉钉消息示例：

```json
{
  "source": "dingtalk",
  "items": [
    {
      "client_message_id": "6f1c2a9e-3b7d-4c2a-9f0e-1a2b3c4d5e6f",
      "external_id": "dws:openMessageId-123",
      "conversation_id": "cidXXXXXXXX",
      "conversation_type": "group",
      "conversation_title": "项目群",
      "sender_id": "user-123",
      "sender_name": "张三",
      "content": "明天上午 10 点项目评审，请准备材料",
      "content_type": "text",
      "received_at": "2026-12-14T09:31:00Z",
      "metadata": {
        "source_device": "android",
        "content_status": "readable"
      },
      "attachments": []
    }
  ]
}
```

规则：

- `source` 允许 `android_notification`、`android_share`、`dingtalk`；其他来源返回 `400 VALIDATION_ERROR`。
- `items` 1–100 条；单条 `content` 0–20,000 字符（`text` 类型不能为空；非文本类型可为空）；`metadata` 最多 20 个键，值只能是字符串/数字/布尔/null。
- `client_message_id` 与 `external_id` 至少提供一个；推荐同时提供。`client_message_id` 用于客户端幂等，`external_id` 用于来源消息去重。
- `external_id` 缺失时服务端用 `dedup_hash` 辅助判重。
- `content_type` 可选，默认 `text`；支持 `text`、`image`、`file`、`link`、`rich`、`unsupported`。
- `conversation_type` 可选：`group` / `direct` / `unknown`；`attachments` 为对象数组，存元数据，不存二进制。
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

### 10.4 触发平台同步（P1，未实现）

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

### 10.5 平台同步状态（P1，未实现）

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

### 10.6 客户端同步记录（DWS Android，已实现）

`POST /messages/sync-records`

Android DWS 适配层在历史同步/实时订阅后上报同步状态，服务端只保存非敏感统计与游标，不保存钉钉 token。

```json
{
  "source": "dingtalk",
  "mode": "history",
  "conversation_id": "cidXXXXXXXX",
  "status": "partial",
  "cursor": {"nextCursor": 123},
  "items_fetched": 10,
  "items_created": 8,
  "duplicates": 2,
  "failures": 1,
  "complete": false,
  "error_code": "messages_list_incomplete",
  "error_message": "分页未完成"
}
```

- `source`：`dingtalk` / `feishu`；`mode`：`history` / `realtime`。
- `status`：`queued/running/succeeded/partial/failed/cancelled`。
- 响应 `201`，字段见 `MessageSyncRecordSerializer`。
- `GET /messages/sync-records`：分页列表；`GET /messages/sync-records/{id}`：详情；跨用户返回 `404 SYNC_NOT_FOUND`。

### 10.7 AI 消息候选（已实现，后端）

服务端通过管理命令 `python manage.py process_external_messages` 对 `external_messages` 执行 AI 理解，产出 `message_insights` 候选。候选默认 `pending`，**必须由用户确认后才创建任务或长期记忆**，不会自动写入。

候选对象：

```json
{
  "id": 88,
  "message_id": 1024,
  "kind": "task",
  "title": "提交项目评审材料",
  "content": "明天下午 3 点前提交",
  "reason": "明确截止时间",
  "confidence": 0.9,
  "payload": {"due_at": "2026-12-15T15:00:00+08:00", "priority": "high"},
  "status": "pending",
  "created_at": "2026-12-14T10:00:00Z",
  "updated_at": "2026-12-14T10:00:00Z"
}
```

`kind`：`task` / `important` / `memory` / `project`；`status`：`pending` / `confirmed` / `ignored`。

| 接口 | 说明 |
| --- | --- |
| `GET /messages/insights?status=pending&kind=task&message_id=1024` | 分页列出当前用户候选 |
| `POST /messages/insights/{id}/confirm` | 确认候选：`task` 创建 `suggested` 任务，`memory/project` 创建 `ai_inferred` 记忆，其余仅标记确认；幂等 |
| `POST /messages/insights/{id}/ignore` | 标记忽略；幂等 |

确认响应：

```json
{
  "insight": {"id": 88, "status": "confirmed"},
  "result_type": "task",
  "task_id": 300,
  "memory_entry_id": null
}
```

- 跨用户访问候选返回 `404 INSIGHT_NOT_FOUND`。
- 任务候选创建的任务 `source=ai_extraction`、`ai_generated=true`、`status=suggested`，用户确认任务后才进入 `todo`。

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
  "project_id": 3,
  "project_name": "Aurora 支付平台",
  "due_expression": "明天上午 10 点",
  "due_precision": "relative",
  "assignee_type": "current_user",
  "assignee_name": null,
  "ai_generated": true,
  "confidence": 0.82,
  "completed_at": null,
  "created_at": "2026-12-10T09:05:00Z",
  "updated_at": "2026-12-10T09:06:00Z"
}
```

> 已实现响应字段：`id/title/description/status/priority/due_at/due_expression/due_precision/assignee_type/assignee_name/project_id/project_name/source/source_message_id/ai_generated/confidence/completed_at/created_at/updated_at`。
>
> **M7.1 新增**：`GET /tasks/{id}/evidence` 返回 `{"task_id": 300, "messages": [ExternalMessage...]}`（包含采纳候选时的证据引用消息及 `source_message_id` 指向的消息，按当前用户隔离；跨用户 `404 TASK_NOT_FOUND`）。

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
- `suggested` / `todo` / `doing` → `cancelled`（PATCH status）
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

- 仅 `todo` / `doing` 可以完成；`suggested` 或 `cancelled` 返回 `409 TASK_STATE_INVALID`。
- 幂等：已完成任务再次调用返回 `200`，`completed_at` 不变。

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

> M1 已实现三层记忆：Profile、MemoryEntry、原始 Conversation/Message。
> 只有 active、未过期、未 `never_mention` 的条目参与 Profile 与检索。

### 12.1 常驻 Profile

`GET /api/v1/memory/profile/`

```json
{
  "mode": "normal",
  "content": "用户偏好结论先行的回答\n用户正在开发 MindFlow 项目",
  "version": 3,
  "generated_at": "2026-12-10T09:00:00Z",
  "usage": {
    "active_entries": 2,
    "entries_chars": 42,
    "profile_chars": 32,
    "profile_limit": 1200
  }
}
```

Profile 由有效记忆条目生成；客户端**不能**直接修改正文。

### 12.2 记忆条目对象

```json
{
  "id": 9,
  "category": "preference",
  "text": "用户偏好结论先行的回答",
  "keywords": ["结论先行", "偏好", "回答方式"],
  "importance": 8,
  "confidence": 0.93,
  "status": "active",
  "source_type": "user_stated",
  "source_conversation_id": 22,
  "source_message_id": 501,
  "evidence": "我喜欢结论先行",
  "never_mention": false,
  "expires_at": null,
  "superseded_by_id": null,
  "conflict_group": null,
  "created_at": "2026-12-10T09:00:00Z",
  "updated_at": "2026-12-10T09:00:00Z"
}
```

`category` 只能是：`identity` / `study` / `goals` / `preference` / `people` / `constraint` / `stack` / `project`。
`status` 只能是：`active` / `archived` / `superseded` / `expired`。
`confidence` 为 0–1 的服务端确定性评分，不是模型自报概率。

### 12.3 记忆列表

`GET /api/v1/memory/entries/?category=preference&status=active&search=结论&page=1&page_size=20&ordering=-importance`

支持分类、状态、关键词/正文搜索、分页、重要度排序。

### 12.4 新增记忆

`POST /api/v1/memory/entries/`

```json
{
  "text": "用户偏好结论先行的回答",
  "category": "preference",
  "keywords": ["结论先行", "偏好"],
  "importance": 8,
  "evidence": "我喜欢结论先行"
}
```

- `text` 目标 40 汉字，硬上限 120 字符。
- `keywords` 2–5 个；缺省时服务端生成。
- `importance` 1–10。
- `confidence` 可选，0–1，默认 1.0（客户端显式写入视为可信）。
- 完全相同内容返回 `200` + 已有条目；语义相近返回 `409 MEMORY_DUPLICATE`。
- 敏感内容返回 `422 MEMORY_SENSITIVE_REJECTED`，不做静默脱敏。
- 有效条目达到上限返回 `409 MEMORY_LIMIT_REACHED`。

### 12.5 详情、修改、归档

- `GET /api/v1/memory/entries/{id}/`
- `PATCH /api/v1/memory/entries/{id}/`，可改 `text/category/keywords/importance/evidence/never_mention/expires_at/status`
- `DELETE /api/v1/memory/entries/{id}/`，逻辑删除（`deleted_at`）；返回 `204`。与归档不同，逻辑删除后不再出现在任何列表/Profile/检索中。**永久删除**不通过此接口。
- `POST /api/v1/memory/entries/{id}/archive/`，归档；原话不删除

不存在或不属于当前用户 → `404 MEMORY_NOT_FOUND`。

### 12.6 记忆设置

`GET /api/v1/memory/settings/`

```json
{
  "mode": "normal",
  "auto_write_enabled": null,
  "auto_write_threshold": null,
  "pending_threshold": null,
  "dreaming_enabled": null,
  "retrieval_top_k": null,
  "max_active_entries": null,
  "updated_at": "2026-12-11T09:00:00Z"
}
```

`PATCH /api/v1/memory/settings/` 可修改任意子集：

```json
{"mode": "normal", "auto_write_threshold": 0.9, "pending_threshold": 0.5}
```

- `mode` 只能是 `normal` / `readonly` / `off`：
  - `normal`：检索、自动写入、生成候选、Dreaming。
  - `readonly`：允许读取，禁止写入/候选/Dreaming。
  - `off`：停止检索、候选、写入与 Dreaming；不删除历史数据。
- 其余字段为**每用户覆盖**；`null` 表示使用服务端默认值。
- `pending_threshold` 不能大于 `auto_write_threshold`，否则 `400 VALIDATION_ERROR`。

### 12.7 记忆候选

- `GET /api/v1/memory/candidates/?status=pending`
- `GET /api/v1/memory/candidates/{id}/`
- `PATCH /api/v1/memory/candidates/{id}/`（修改文本/分类/关键词/重要度/证据）
- `POST /api/v1/memory/candidates/{id}/confirm/`
- `POST /api/v1/memory/candidates/{id}/reject/`

候选对象额外包含 `confidence`（0–1）、`basis`（explicit/inferred）、`scope`（self/other/general）。

- 候选不会进入 Profile 或正式检索；确认后才写入 `memory_entries` 并重建 Profile。
- 自动记忆开启时，高置信度条目直接写入，只有中等置信度、冲突或关系不明确的信息进入候选。
- AI 推断/提取的候选即使进入候选，确认前也不是用户事实。

### 12.8 遗忘

`POST /api/v1/memory/forget/`

```json
{"scope": "entry", "entry_id": 9}
{"scope": "turn", "message_id": 501}
{"scope": "never_mention", "entry_id": 9}
{"scope": "never_mention", "topic": "某个话题"}
{"scope": "allow_mention", "entry_id": 9}
{"scope": "allow_mention", "topic": "某个话题"}
{"scope": "disable"}
```

- `entry`：归档该条记忆；原话保留。
- `turn`：归档该轮对话派生的记忆，并拒绝该轮待确认候选。
- `never_mention`：条目不再进入 Profile/检索；topic 会加入“不要主动提起”列表。
- `allow_mention`：解除条目或 topic 的 never_mention 限制；条目/主题恢复后重新参与 Profile/检索。该 scope 为新增行为，不改变其他 scope。
- `disable`：将记忆模式设为 `off`。

### 12.9 写入纪律

- 写入前做精确 hash 查重 + 关键词/近似查重；相同事实不重复。
- 冲突/近似内容返回 409，优先修改原记录；保留 `superseded_by`、`conflict_group` 扩展位。
- 敏感信息第一层检测（凭据、证件、金融账号、手机号、精确住址、健康诊断、敏感身份），命中拒写；检测异常时自动写入 fail-closed（拒绝自动写入）。
- 容量默认 200 条 active，可按用户覆盖；达到上限时拒绝新增并提示合并/归档。
- Profile/条目/候选/设置/审计/Dreaming/向量状态均按用户隔离；跨用户 404。
- 逻辑删除（`DELETE /entries/{id}/`）与归档、永久删除是三种不同语义。
- 彻底删除服务 `purge_user_data` 已扩展为同时清理 Dreaming/操作队列/向量 outbox/Qdrant points；**本阶段仍未暴露危险删除 HTTP 接口**，需要额外的确认流程。

### 12.10 自动记忆与关系

聊天成功后，Worker 对用户原话执行：敏感检测 → 确定性置信度 → 关系判定 → 自动写入 / 进入候选 / 丢弃。

- 服务端**不信任**模型自报的置信度；`confidence` 由第一/第三人称、显式指令、长期性、证据、冲突等信号计算。
- 关系：`add`（新增）、`supplement`（补充，保留旧条目）、`update`（替代，旧条目 `superseded`）、`conflict`/`pending`（进入候选）、`noop`（重复）。
- 自动写入复用与手动写入相同的校验链；遇到重复不会让 Worker 失败。

### 12.11 Dreaming

- `GET /api/v1/memory/dreaming/`：最近 20 次运行记录（当前用户）。
- `POST /api/v1/memory/dreaming/`：入队一次手动 Dreaming，返回 `202` + `pending` 运行记录；同一用户已有 pending/running 时返回 `409 MEMORY_DREAMING_RUNNING`。
- `GET /api/v1/memory/dreaming/{id}/`：运行详情；不存在或非本人返回 `404 MEMORY_DREAMING_NOT_FOUND`。

运行记录字段：`id/status/trigger/cursor_from/cursor_to/counts/error_code/started_at/finished_at/created_at/updated_at`。
`status`：`pending/running/succeeded/failed/partial`。运行由后台 Worker（`run_memory_dreaming`）执行。

### 12.12 审计

`GET /api/v1/memory/audit/?action=entry_created&page=1&page_size=20`

返回分页审计记录：`id/action/target_type/target_id/details/created_at`。
`details` 只含动作、ID、哈希、字段名、置信度等，不含记忆正文、密码或 Token。

### 12.13 混合检索

`GET /api/v1/memory/search/?q=咖啡&limit=8`

```json
{
  "query": "咖啡",
  "results": [
    {"entry": {"id": 9, "text": "用户喜欢喝咖啡", "...": "..."}, "score": 0.032}
  ]
}
```

- `q` 必填，缺失返回 `400 VALIDATION_ERROR`。
- 关键词/bigram 检索与向量语义检索合并（RRF）；向量不可用时自动降级为关键词。
- 每条命中都会回查 PostgreSQL 当前状态；`archived/expired/deleted/never_mention` 不会返回。
- `limit` 1–50，缺省使用用户/服务端 Top-K。

### 12.14 向量同步状态

`GET /api/v1/memory/vector/status/`

```json
{"enabled": false, "available": false, "counts": {"pending": 0, "synced": 0, "failed": 0, "processing": 0, "deleted": 0, "delete_pending": 0}}
```

仅统计当前用户的 `memory_vector_docs`。`available=false` 表示 Qdrant 客户端不可用或服务未启用。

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


---

## 17. M7 AI 上下文智能接口

> 实现状态：后端已实现并测试（MOCK_TESTED）；真实 DeepSeek / 真实钉钉联调未验证。所有接口认证、按当前用户隔离，跨用户返回 404。

### 17.1 消息上报扩展字段

`POST /messages/ingest` 的 item 新增可选字段：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `sent_at` | RFC 3339 | 平台消息发送时间；同时保留 `received_at`（采集/接收时间）与 `created_at`（入库时间） |
| `is_edited` / `edited_at` | bool / RFC 3339 | 编辑标记；重复上报且内容变化时更新原文并重新排队分析 |
| `is_recalled` / `recalled_at` | bool / RFC 3339 | 撤回标记；原始记录保留，分析时标记 `ai_status=skipped`、`filter_reason=recalled` |

`GET /messages/{id}` 与列表额外返回 `sent_at`、`is_edited`、`edited_at`、`is_recalled`、`recalled_at`、`filter_reason`。

### 17.2 分析任务（异步、可重试）

分析由消息入库自动排队（不阻塞入库，不调用模型），也可手动触发。状态机：

```text
pending -> processing -> succeeded
                     -> retry_waiting -> processing
                     -> failed（达到 max_attempts；可 POST retry）
```

`GET /messages/analysis-runs?status=&conversation_id=&source=`：分页列表。

`POST /messages/analysis-runs`：

```json
{
  "conversation_id": "cid-1",
  "source": "dingtalk",
  "force": false
}
```

- 同一会话只允许一个 `pending/processing/retry_waiting` 活跃任务；重复触发返回同一任务。
- 响应 `202`：`{"scheduled": 1, "runs": [AnalysisRun]}`；无待分析消息时 `scheduled=0`。
- `GET /messages/analysis-runs/{id}`：返回任务状态、尝试次数、`error_code/error_message`、`model`、`prompt_name/prompt_version`、token 用量、`result_summary`。

`POST /messages/analysis-runs/{id}/retry`：仅 `failed` 允许；进行中/成功返回 `409 ANALYSIS_RUN_STATE_INVALID`。

`GET /messages/analysis-status?conversation_id=cid-1&source=dingtalk`：

```json
{
  "context": { "...ConversationContext..." },
  "latest_run": { "...AnalysisRun..." },
  "recent_runs": []
}
```

### 17.3 会话上下文与排除

`ConversationContext` 包含：`conversation_id`、`source`、`analysis_enabled`、`context_version`、`pending_analysis`、`pending_message_count`、`last_analyzed_message_id`、`last_analyzed_at`、`summary`、`summary_evidence_ids`。

- `GET /messages/analysis-contexts?source=&analysis_enabled=`
- `GET /messages/analysis-contexts/{id}`
- `PATCH /messages/analysis-contexts/{id}`：`{"analysis_enabled": false}` 排除该会话；重新启用时把 `filter_reason=conversation_excluded` 的消息恢复为待分析并排队。
- 不删除原始消息；被排除会话只影响分析。

### 17.4 AI 洞察对象（`ai_insights`）

```json
{
  "id": 5,
  "kind": "deadline",
  "title": "项目初版提交",
  "content": "需要提交项目初版及说明文档",
  "reason": "老师明确要求",
  "severity": "",
  "time_expression": "下周三之前",
  "normalized_at": null,
  "time_precision": "relative",
  "confidence": 0.82,
  "confidence_level": "high",
  "model_confidence": 0.96,
  "evidence_count": 2,
  "requires_confirmation": true,
  "project_id": 3,
  "project": {"id": 3, "name": "Aurora 支付平台", "status": "active", "keywords": ["支付"]},
  "project_confidence": 0.92,
  "project_status": "suggested",
  "status": "pending",
  "conversation_id": "cid-1",
  "payload": {},
  "evidence": [
    {"id": 1, "evidence_role": "primary", "evidence_type": "message", "position": 0,
     "message": {"id": 101, "sender_name": "老师", "conversation_title": "项目群", "content": "...", "received_at": "2026-12-14T09:00:00Z"}}
  ],
  "feedback": [],
  "created_at": "2026-12-14T10:00:00Z",
  "updated_at": "2026-12-14T10:00:00Z"
}
```

- `kind`：`summary/event/deadline/notification/decision/progress/risk/problem/requirement/discussion/commitment/cancellation/update/conflict/project/memory`。
- `status`：`pending/confirmed/ignored/superseded`。
- `confidence` 是服务端结合模型置信度、证据数量、时间精度、负责人明确度、冲突与历史支持计算后的确定性分值；`model_confidence` 保留模型原始值。
- `project_status=suggested` 表示 AI 建议关联，不修改项目资料；用户确认候选/洞察后才变为 `confirmed`。
- `GET /messages/intelligence/insights?kind=&status=&project_id=&conversation_id=&since=&until=&ordering=`
- `GET /messages/intelligence/insights/{id}`（含 `feedback`）
- `GET /messages/intelligence/insights/{id}/evidence`
- `POST /messages/intelligence/insights/{id}/confirm` 或 `/ignore`：请求体可选 `{"note": "..."}`；确认已忽略的洞察返回 `409 CONFLICT`，忽略已确认的洞察返回 `409 CONFLICT`；重复相同操作幂等。

### 17.5 任务候选对象（`task_candidates`）

```json
{
  "id": 9,
  "action": "create",
  "status": "pending",
  "title": "整理项目说明文档",
  "description": "准备项目初版提交所需的说明文档",
  "reason": "明确要求",
  "assignee_type": "unassigned",
  "assignee_name": null,
  "due_expression": "明天",
  "normalized_due_at": null,
  "due_precision": "relative",
  "priority": "medium",
  "project_id": 3,
  "project": {"id": 3, "name": "Aurora 支付平台", "status": "active", "keywords": []},
  "project_confidence": 0.5,
  "project_status": "suggested",
  "target_task_id": null,
  "target_task": null,
  "accepted_task_id": null,
  "confidence": 0.61,
  "confidence_level": "medium",
  "evidence_count": 1,
  "requires_confirmation": true,
  "conversation_id": "cid-1",
  "payload": {},
  "evidence": [],
  "created_at": "2026-12-14T10:00:00Z",
  "updated_at": "2026-12-14T10:00:00Z"
}
```

- `action`：`create/update/complete/cancel`；`status`：`pending/accepted/edited/ignored/superseded`。
- 负责人区分：`current_user` / `other`（带 `assignee_name`）/ `unassigned`；群聊中他人承诺不会默认分配给当前用户。
- 任务去重：同用户同语义任务不会重复生成候选；已有任务截止时间/负责人/完成/取消变化时生成 `update/complete/cancel` 候选；用户忽略后相同语义候选被抑制。
- `GET /messages/task-candidates?status=&action=&project_id=&conversation_id=&ordering=`
- `GET /messages/task-candidates/{id}`（含 `evidence` 与 `feedback`）
- `PATCH /messages/task-candidates/{id}`：仅 `pending` 可修改，字段白名单 `title/description/priority/due_at/due_expression/due_precision/assignee_type/assignee_name/project_id`。
- `POST /messages/task-candidates/{id}/accept`：可带同名字段覆盖；采纳是用户明确确认，因此 `create` 生成 `status=todo`、`source=ai_extraction`、`ai_generated=true` 的正式任务（`update/complete/cancel` 更新关联 `target_task`）；返回：

```json
{"candidate": { "...candidate..." }, "task": { "...TaskSerializer..." }}
```

- 重复采纳幂等返回同一任务；已忽略候选采纳返回 `409 TASK_CANDIDATE_STATE_INVALID`；关联任务不存在或状态变化返回 `409 TASK_STATE_INVALID`。
- `POST /messages/task-candidates/{id}/ignore`：可选 `{"note": "..."}`；记录反馈并抑制重复推荐；重复忽略幂等。
- `GET /messages/feedback?action=&insight_id=&task_candidate_id=`：用户反馈历史（`accept/edit/ignore`，含 `before/after/note/fingerprint/semantic_key`）。

### 17.6 智能工作台聚合与项目动态

`GET /messages/intelligence/overview?since=&until=&project_id=`：

```json
{
  "window": {"from": "2026-12-13T00:00:00Z", "to": "2026-12-14T10:00:00Z"},
  "summaries": {
    "insights": [],
    "conversations": []
  },
  "important": [],
  "risk": [],
  "task_candidates": [],
  "projects": [
    {"id": 3, "name": "Aurora 支付平台", "status": "active", "keywords": [], "pending_insights": 1, "pending_task_candidates": 1}
  ],
  "analysis_runs": [],
  "counts": {"important": 0, "risks": 0, "task_candidates": 1, "summaries": 1}
}
```

- 默认时间窗为近 24 小时以上（UTC 当日起点前一天至当前）；响应显式返回 `window`，客户端必须展示数据时间范围；无数据返回空数组，不返回示例数据。
- `GET /messages/intelligence/project-feed?project_id=3`：返回 `project`、`insights`、`task_candidates`、`tasks`，均含证据引用，可追溯到原始消息。

### 17.7 任务接口扩展（M7）

`Task` 对象新增字段：`project_id`、`assignee_type`、`assignee_name`、`due_expression`、`due_precision`；`GET /tasks/?project_id=` 支持按项目筛选。`POST/PATCH /tasks` 支持 `project_id`（必须属于当前用户，否则 `404 PROJECT_NOT_FOUND`）与上述字段。

### 17.8 项目接口（M7 最小模型）

- `GET /projects/?status=&search=`：分页列表。
- `POST /projects/`：`{"name": "Aurora 支付平台", "description": "...", "goals": "...", "keywords": ["支付"]}`；同名（未删除）返回 `409 CONFLICT`。
- `GET/PATCH/DELETE /projects/{id}/`：详情、修改、软删除；跨用户 `404 PROJECT_NOT_FOUND`。
- AI 分析只读取项目上下文并建议关联，不会自动创建或修改正式项目。


---

## 18. M7.1 验收补充（2026-12-15）

- `GET /tasks/{id}/evidence`：返回任务证据消息列表（`task_id` + `messages`，字段同外部消息对象）；用于 Android 任务详情展示来源证据。
- `Task` 对象补充 `project_name`（只读，关联项目名或 null）。
- 消息 AI 分析仅在后端通过 `process_analysis_runs` / `evaluate_m7_analysis` 执行；`POST /messages/analysis-runs` 仅入队不直接调用模型。
- DeepSeek Provider 新增：`response_format={"type":"json_object"}`（`M7_ANALYSIS_JSON_MODE`, 默认 true）；HTTP 402 映射 `AI_QUOTA_EXCEEDED`（不重试）；400/404 等非可重试错误不重试；`finish_reason=length` / `content_filter` / 空 `choices` 明确映射为 `AI_OUTPUT_INVALID` / `AI_EMPTY_RESPONSE`；`429/5xx/超时` 有界重试。
- OpenAPI 快照生成/校验命令：`python manage.py openapi_snapshot`（生成 `docs/api/openapi.yaml`）与 `python manage.py openapi_snapshot --check`（CI/本地一致性检查；当前快照已更新，生成 0 errors / 8 个 enum 命名 warning）。
- Android Gradle Wrapper 使用官方 `https://services.gradle.org/distributions/gradle-8.14.5-bin.zip`，不再引用开发者本机路径。


---

## 19. M7.2 会话级授权接口与三层权限（2026-12-15 实现）

### 19.1 授权模型

每个用户 + 来源（`dingtalk`/`feishu`）+ 会话（`conversation_id`，使用 DWS 稳定会话标识，不按会话名称判断）维护一条授权记录：

- `status`：`unauthorized`（默认）/`authorized`/`paused`/`revoked`/`unavailable`（`is_available=false` 时对外有效状态为 unavailable）。
- 三层权限默认全部为 `false`：`collection_enabled`（采集）/`upload_enabled`（上传）/`ai_analysis_enabled`（AI 分析）。
- 一致性约束：上传需要采集开启；AI 分析需要采集+上传开启；关闭采集会级联关闭上传与 AI 分析；非法组合返回 `400 VALIDATION_ERROR`。
- 有效性：只有 `status=authorized`、会话可用且对应层开关开启时权限才生效。暂停保留配置但全部失效；撤销清空开关，需重新授权。
- 新会话由 `sync` 注册时默认 `status=unauthorized`、三层均 false；不会自动加入同步/上传/分析。同步状态与授权状态独立：已授权但同步失败不会自动撤销授权。
- 撤销/暂停/关闭 AI 权限会：阻止后续上传（服务端 ingest 拒绝 `CONVERSATION_UNAUTHORIZED`）、取消待执行/重试中/处理中 `AnalysisRun`（`status=failed,error_code=CONVERSATION_PERMISSION_DENIED`）、在 pipeline 调模型前及持久化前再次校验，阻止模型调用与结果落库；**不会自动删除**已上传消息、洞察、任务或长期记忆。
- 审计：所有变更新增 `conversation_authorization_events` 记录（操作者、动作、变更前后快照、原因、时间，不含消息正文）。

### 19.2 接口

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/messages/conversation-authorizations?status=&source=&conversation_id=&search=` | 分页列出当前用户会话授权（状态/权限/可用性/最近同步信息） |
| POST | `/messages/conversation-authorizations/sync` | 同步 DWS 会话列表：`{"source":"dingtalk","conversations":[{"conversation_id":"cid","name":"群名","type":"group","available":true}],"complete":true}`；新会话默认未授权；`complete=true` 时缺失会话标记 `unavailable`，重现时恢复原授权状态 |
| GET | `/messages/conversation-authorizations/{id}` | 授权详情 |
| PATCH | `/messages/conversation-authorizations/{id}` | 修改三层开关：`{"collection_enabled":true,"upload_enabled":true,"ai_analysis_enabled":false,"reason":"可选"}` |
| POST | `/messages/conversation-authorizations/{id}/grant` | 授权会话；默认开启采集，上传/AI 默认关闭；可显式传三层开关；不可用会话返回 `409 CONVERSATION_STATE_INVALID` |
| POST | `/messages/conversation-authorizations/{id}/pause` | 暂停（保留开关、全部权限失效、取消活跃 AnalysisRun） |
| POST | `/messages/conversation-authorizations/{id}/resume` | 恢复已暂停会话（需会话可用且保留采集权限） |
| POST | `/messages/conversation-authorizations/{id}/revoke` | 撤销（清空开关、取消活跃 AnalysisRun；不删除历史数据） |
| GET | `/messages/conversation-authorization-events?authorization_id=&conversation_id=&action=&source=` | 分页查询授权审计事件 |

授权对象字段：`id,source,conversation_id,conversation_name,conversation_type,status,authorization_status,is_available,collection_enabled,upload_enabled,ai_analysis_enabled,effective_collection,effective_upload,effective_ai_analysis,authorized_at,paused_at,revoked_at,last_sync_at,last_sync_status,last_sync_error,created_at,updated_at`。

错误语义补充：
- `POST /messages/ingest` 对 `dingtalk`/`feishu` 消息，在服务端重新校验当前用户该会话 `effective_upload=true`；未授权/暂停/撤销/不可用/未开上传均返回单条 `rejected/error_code=CONVERSATION_UNAUTHORIZED`，不写入消息、不排队分析（重复上报同样拒绝）。`android_notification`/`android_share` 不走该会话授权层。
- `POST /messages/analysis-runs` 指定 `conversation_id` 时，若未获得有效 AI 分析授权返回 `403 CONVERSATION_PERMISSION_DENIED`；worker 执行前后及持久化前再次校验，撤销时不会调用模型或落库结果。
- 权限校验以服务端数据库为准，不信任客户端传入的授权状态。

### 19.3 可观测性接口

`GET /api/v1/messages/intelligence/observability`（认证 + 用户隔离）返回不含消息正文的统计：

```json
{
  "authorizations": {"total": 2, "unauthorized": 1, "authorized": 1, "paused": 0, "revoked": 0, "unavailable": 0, "effective_collection": 1, "effective_upload": 1, "effective_ai_analysis": 1},
  "contexts": {"total": 1, "pending": 0, "pending_messages": 0},
  "analysis_runs": {"succeeded": 1, "total": 1, "success_rate": 1.0, "failure_rate": 0.0, "average_duration_ms": 1200.0, "average_tokens": 2800.0, "total_tokens": 2800, "duplicate_skips": 0},
  "task_candidates": {"pending": 0, "accepted": 1, "edited": 0, "ignored": 0, "total": 1, "acceptance_rate": 1.0},
  "messages": {"total": 1, "by_ai_status": {"processed": 1}},
  "sync_records": {"total": 0, "by_status": {}}
}
```

### 19.4 M7.2 任务与检索相关

- 任务提取 Prompt 升级 `task_extraction/v3.md`（`ANALYSIS_PROMPT_VERSION=ctx-v1+task-v3+proj-v1+conflict-v1+info-v1`）：明确拆分/合并/进度更新规则；服务端继续做 pending 候选合并、相似任务关联与证据合并；证据引用区分 `primary/supporting`（直接证据）与 `context`（历史/检索上下文，`evidence_type=context`）。
- 任务证据当前最多引用 5 条输入消息，全部经存在性/归属/撤回校验。

---

## 20. M8 Agent 控制面接口（`/api/v1/agent/`）

> 详细契约见 [M8_API_DESIGN.md](../agent/M8_API_DESIGN.md) 与 `docs/api/openapi.yaml`（0 errors / 10 warnings）。所有接口 JWT 认证、按当前用户隔离、跨用户 404；分页 `page/page_size`。

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/agent/overview` | 策略/Profile、活跃/完成运行数、待审批数、最近运行 |
| GET/POST | `/agent/runs` | 运行列表 / 创建运行（`Idempotency-Key` 或 `idempotency_key` 幂等） |
| GET | `/agent/runs/{id}` | 运行详情（含 active_plan、steps） |
| POST | `/agent/runs/{id}/cancel` | 取消运行（`reason?`；终态 409；不删除历史） |
| POST | `/agent/runs/{id}/pause` | 暂停（queued/planning/ready/running/retrying） |
| POST | `/agent/runs/{id}/resume` | 恢复（仅 paused；Kill Switch/停止策略拒绝） |
| POST | `/agent/runs/{id}/replan` | 请求手动重新规划（新 Plan 版本） |
| GET | `/agent/runs/{id}/plan` | 当前/指定 `version` 计划与版本列表 |
| GET | `/agent/runs/{id}/events` | 有序事件（`after_sequence` 游标 + 分页） |
| GET | `/agent/runs/{id}/executions` | 工具执行审计（脱敏输入/输出、attempts、耗时） |
| GET | `/agent/approvals`、`/agent/approvals/{id}` | 审批列表/详情（查询时过期超时审批） |
| POST | `/agent/approvals/{id}/approve` | 批准（`note?`；仅 pending 未过期；再校验 Policy/Grant 后入队） |
| POST | `/agent/approvals/{id}/reject` | 拒绝（`reason?`；不执行并结束运行） |
| GET | `/agent/tools`、`/agent/tools/{id}` | 已注册工具定义（服务端维护，模型不可创建） |
| GET/POST | `/agent/tool-grants` | 授权列表 / 创建授权（同一工具重复 409） |
| GET/PATCH | `/agent/tool-grants/{id}` | 查看/更新范围/风险/审批模式/启用（已撤销不可重新启用） |
| POST | `/agent/tool-grants/{id}/revoke` | 撤销授权（取消关联待审批/阻塞等待运行） |
| GET/PATCH | `/agent/policy` | 策略读取/更新（version+1，旧审批失效） |
| POST | `/agent/kill-switch` | 用户级 Kill Switch（`{enabled, reason?}`；开启即取消所有活跃运行/审批/任务） |
| GET/POST | `/agent/triggers`、PATCH `/agent/triggers/{id}` | 有限主动执行触发器管理 |

新增错误码：`AGENT_DISABLED`、`AGENT_RUN_NOT_FOUND`、`AGENT_RUN_STATE_INVALID`、`AGENT_PLAN_NOT_FOUND`、`AGENT_PLAN_INVALID`、`AGENT_STEP_NOT_FOUND`、`AGENT_APPROVAL_NOT_FOUND`、`AGENT_APPROVAL_STATE_INVALID`、`AGENT_TOOL_NOT_FOUND`、`AGENT_TOOL_DENIED`、`AGENT_TOOL_INPUT_INVALID`、`AGENT_GRANT_NOT_FOUND`、`AGENT_GRANT_INVALID`、`AGENT_KILL_SWITCH`、`AGENT_BUDGET_EXCEEDED`、`AGENT_DEADLINE_EXCEEDED`、`AGENT_TRIGGER_NOT_FOUND`。

M8.6 契约补充：
- `Approval` 对象新增只读字段 `plan_version`、`grant_id`、`grant_version`；审批绑定 AgentRun/Step/Plan 版本/Tool/参数哈希/Policy 版本/Grant 身份与版本/过期时间，任一变化旧审批失效。
- `ToolGrant` 对象新增只读 `version`（创建为 1，PATCH/撤销递增）；审批响应/执行校验使用最新版本。
- 计划对象 `plan_json` 包含 `prompt_version=agent-plan-v1`、`schema_version=1.0`；运行完成 result 与 budget_used 记录 tool_calls/model_calls/tokens/prompt_tokens/completion_tokens/retries/replans。
- 取消/Kill Switch 会将活跃 Approval/Step/ToolExecution/Job 状态同步为 cancelled；审批过期由查询/Worker 标记并在运行上体现 EXPIRED/APPROVAL_EXPIRED。

安全契约：消息授权（采集/上传/AI）与工具执行授权独立；未授权工具默认拒绝；审批绑定输入哈希与策略版本；Kill Switch/撤销立即生效；模型输出永不直接执行。
