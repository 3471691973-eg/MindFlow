# Django 后端开发规范

> 状态：已设计（2026-12-10）
> 基线：Python 3.11.9（当前环境；Django 5.2 支持 3.11+）+ Django 5.2 LTS + Django REST Framework + PostgreSQL 16 + Redis 7 + Celery（骨架未启用）
> 相关：[API 契约](../api/API_CONVENTIONS.md) · [数据库](../database/DATABASE.md) · [AI 规范](../ai/AI_GUIDELINES.md) · [安全规范](../security/SECURITY.md)
>
> **当前仓库只存在 `backend/.env.example`，没有 Django 业务代码**。以下结构是骨架建立后的目标形态。

---

## 1. 工程结构

```
backend/
├── manage.py
├── pyproject.toml                 # 工具配置（ruff、pytest、coverage）
├── requirements/
│   ├── base.txt                   # 运行依赖，锁定版本
│   ├── dev.txt                    # 测试、lint、调试
│   └── prod.txt                   # gunicorn 等生产依赖
├── .env.example
├── config/
│   ├── __init__.py
│   ├── settings/
│   │   ├── base.py
│   │   ├── dev.py
│   │   ├── prod.py
│   │   └── test.py
│   ├── urls.py
│   ├── wsgi.py
│   ├── asgi.py
│   └── celery.py
├── apps/
│   ├── common/                    # 抽象模型、异常、分页、权限、中间件、任务名常量
│   ├── users/
│   ├── external_messages/         # 消息域；避免与 django.contrib.messages 标签冲突
│   ├── tasks/
│   ├── memory/
│   ├── ai/
│   └── integrations/
├── static/
└── media/                         # MVP 仅本地开发；生产使用对象存储
```

### 1.1 App 职责

| App | 职责 | 不负责 |
| --- | --- | --- |
| `common` | 基类、异常、异常处理器、分页、权限、request_id、Celery 任务名常量 | 业务逻辑 |
| `users` | 用户模型与资料、认证的领域入口、用户隔离基础 | 平台凭证、AI |
| `external_messages` | 消息来源、外部消息、同步记录、入库去重、消息 API | 调用 LLM、平台 SDK |
| `tasks` | 任务模型、状态机、任务 API | AI 提取实现 |
| `memory` | 用户记忆模型、去重、记忆 API | 向量检索（P2） |
| `ai` | 会话、AI 消息、DeepSeek 客户端、Prompt、上下文、记忆检索注入、提取服务、用量 | 平台消息采集 |
| `integrations` | 平台连接、适配器、Webhook、同步触发 | 消息核心业务规则 |

### 1.2 App 内部结构

```
apps/tasks/
├── __init__.py
├── apps.py
├── models.py
├── selectors.py                   # 读查询
├── services.py                    # 写操作与业务编排
├── exceptions.py                  # 领域异常（可选，复杂时拆）
├── api/
│   ├── __init__.py
│   ├── serializers.py
│   ├── views.py
│   ├── filters.py
│   └── urls.py
├── migrations/
├── admin.py
└── tests/
    ├── test_services.py
    ├── test_selectors.py
    └── test_api.py
```

`ai` 额外包含：

```
apps/ai/
├── llm/
│   ├── base.py                    # LLMClient 接口
│   ├── deepseek.py                # DeepSeek 实现
│   ├── errors.py
│   └── cost.py
├── prompts/
│   ├── chat/system/v1.md
│   └── task_extraction/v1.md
├── services/
│   ├── chat.py
│   ├── context.py
│   ├── extraction.py
│   └── usage.py
├── tasks.py                       # Celery 任务
└── api/
```

`integrations` 额外包含：

```
apps/integrations/
├── base.py                        # PlatformAdapter、NormalizedMessage
├── models.py                      # PlatformConnection
├── selectors.py
├── services.py
├── tasks.py
├── dingtalk/                      # 未来平台 Webhook/OAuth 预留；不是 DWS 运行位置
├── feishu/
└── api/
```

> 钉钉 DWS 核心运行在 Android 采集层（`collector/dws/`），不放进 Django 后端。后端 `integrations` 只负责未来平台连接/Webhook 或必要的服务端适配；钉钉 token 不进后端。

---

## 2. 分层职责（强制）

```
URL → View → Serializer → Service → Model/Selector → DB
                     ↘ Adapter（外部平台/AI）
```

| 层 | 允许 | 禁止 |
| --- | --- | --- |
| Model | 字段、约束、索引、简单属性、`__str__` | HTTP、LLM、平台 SDK、复杂业务编排 |
| Serializer | 输入校验、输出表示、字段映射 | 多步业务写操作、事务编排、外部调用 |
| View | 认证/权限、解析参数、调用 Service/Selector、返回响应、状态码 | 业务规则、直接改多个模型、拼接复杂查询、调用 LLM |
| Service | 用例编排、事务、权限归属校验、领域异常、跨 app 协作 | 返回 DRF Response、读取 request 对象、渲染 |
| Selector | 用户隔离的读查询、过滤、排序、`select_related` | 写操作、事务、外部调用 |
| Adapter | 外部系统协议、签名、重试、数据规范化 | 直接返回 HTTP 响应、跨领域业务决策 |
| Celery Task | 薄封装、幂等、重试策略 | 复杂业务逻辑（调用 Service） |

### 2.1 关于 Repository

本项目**不单独建 Repository 层**：

- 读操作由 `selectors.py` 承担（等价于查询仓库）。
- 写操作由 `services.py` 承担（用例 + 事务）。
- Django ORM 已是数据访问抽象，再包一层 Repository 只会增加转发代码。

如果未来出现多种存储后端或复杂缓存策略，再评估引入 Repository，并新增 ADR。

### 2.2 Service 规范

```python
# apps/tasks/services.py
from django.db import transaction
from apps.common.exceptions import AppError
from apps.tasks.models import Task
from apps.tasks.selectors import get_task_for_user


def confirm_task(*, user, task_id: int) -> Task:
    with transaction.atomic():
        task = get_task_for_user(user=user, task_id=task_id)
        if task.status != Task.Status.SUGGESTED:
            raise AppError(
                code="TASK_STATE_INVALID",
                message="只有建议状态的任务可以确认",
                status=409,
            )
        task.status = Task.Status.TODO
        task.save(update_fields=["status", "updated_at"])
    return task
```

规则：

- 关键字参数优先，必须显式接收 `user`（或已验证的归属对象）。
- 返回领域对象，不返回 `Response`。
- 事务在 Service 内；外部 HTTP/LLM 调用必须在事务外。
- 业务错误抛 `AppError` 子类，不抛 DRF `ValidationError`（Serializer 层除外）。
- 捕获 `IntegrityError` 并转换为明确的业务错误，不吞掉未知异常。
- 不在 Service 中读取 `request`；需要的信息由 View 传入。
- 不在 Model 的 `save()` 中做副作用（发消息、调用外部 API）。

---

## 3. URL 与版本

```
config/urls.py
  ├── /admin/
  ├── /health/                 # 健康检查（无认证，返回最小信息）
  └── /api/v1/
        ├── auth/
        ├── ai/conversations/
        ├── ai/extractions/
        ├── external_messages/
        ├── tasks/
        ├── memories/
        └── integrations/connections/
```

规则：

- 版本在 URL 前缀，不在 Header；`v1` 内保持向后兼容。
- 路由集中注册，app 内 `api/urls.py` 暴露相对路径。
- 优先显式 `path()` + 类视图，便于契约阅读；纯 CRUD 可使用 ViewSet + Router，但必须在契约文档中列明。
- URL 名称：`<resource>-list`、`<resource>-detail`、`<resource>-action`。
- 不在 URL 中暴露内部实现（如 `/get_task_by_id/`）。
- 末尾斜杠统一保留（Django 默认），客户端按契约带斜杠。

---

## 4. 统一响应与异常

### 4.1 成功响应

- 直接返回数据，不使用 `{code, data}` 包裹。
- 创建返回 `201` + 资源；删除返回 `204`；异步接受返回 `202`。
- 序列化由 Serializer 完成，View 不手工拼字典（除极少数聚合响应）。

### 4.2 异常

`common/exceptions.py`：

```python
class AppError(Exception):
    code = "INTERNAL_ERROR"
    status = 500

    def __init__(self, *, code=None, message="服务异常", status=None, details=None):
        self.code = code or self.code
        self.message = message
        self.status = status or self.status
        self.details = details
        super().__init__(message)
```

`common/exception_handler.py` 注册到 DRF `EXCEPTION_HANDLER`：

- `AppError` → `{error: {code, message, details, request_id}}`。
- DRF `ValidationError` → `VALIDATION_ERROR` + 字段错误。
- `PermissionDenied` → `AUTH_PERMISSION_DENIED`。
- `NotFound` → 对应资源码（由 Service 主动抛出更精确的 code）。
- 未捕获异常 → 日志记录堆栈 + request_id，响应 `500 INTERNAL_ERROR`，不泄露细节。

错误码集中定义在 `common/error_codes.py`，与 API 文档一致；禁止散落字符串。

### 4.3 请求 ID

- `RequestIdMiddleware` 读取 `X-Request-Id`（校验长度/字符），否则生成。
- 写入 `request.request_id`，响应头回显。
- 日志、AI 用量记录、错误响应都带同一个 ID。

---

## 5. 参数验证

- 输入校验在 Serializer；View 只调用 `is_valid(raise_exception=True)`。
- 跨字段规则放在 Serializer 的 `validate()`（格式），业务不变量放在 Service（状态、归属、冲突）。
- 禁止在 View 中手写 `request.data.get(...)` 做校验。
- 查询参数用 Filter/自定义校验，非法值返回 `VALIDATION_ERROR`。
- 文件上传校验大小、类型、真实文件头。
- 所有字符串限制长度；所有枚举校验取值；所有 ID 校验整数与归属。

---

## 6. 分页与查询

- 自定义 `PageNumberPagination`：`page_size=20`、`max_page_size=100`、`page_size_query_param="page_size"`。
- 响应键：`count`、`next`、`previous`、`results`。
- 列表查询：
  - 必须按用户过滤。
  - 必须 `select_related` / `prefetch_related` 避免 N+1。
  - 必须有限制排序白名单。
  - 禁止无分页返回全量。
- 筛选集中在 `filters.py` 或 selector，不在 View 中散落。
- 复杂聚合查询写测试并用 `EXPLAIN ANALYZE` 检查。

---

## 7. 认证与权限

- JWT：`djangorestframework-simplejwt`；access 30 分钟、refresh 30 天、轮换 + 黑名单。
- 默认权限：`IsAuthenticated`（全局配置），注册/登录/刷新/退出显式 `AllowAny`；退出必须校验请求体中的 refresh 并吊销对应会话，无效 refresh 也返回 204。
- 不使用 Session 认证给移动端；Admin 保留 Session。
- 对象级权限：通过 selector 以 `user` 过滤，获取不到即 404。
- 禁止在 View 中接受客户端传入的 `user_id`。
- 管理员接口使用 `IsAdminUser`，并限制来源（内网/VPN）。
- 登录失败信息统一，不区分“用户不存在/密码错误”。

---

## 8. 数据库与事务

- 模型与迁移遵循 [数据库规范](../database/DATABASE.md)。
- 事务边界在 Service；一个用例一个 `atomic()`。
- 需要并发控制时使用 `select_for_update()`（如任务确认、记忆去重），并保持锁范围最小。
- 不在事务中调用 LLM、平台 API、发送邮件/推送。
- 批量写入使用 `bulk_create` / `bulk_update`，注意唯一约束冲突处理。
- 软删除通过默认管理器过滤，禁止在业务代码中到处写 `deleted_at__isnull=True`。
- 禁止裸 SQL；确需使用时必须参数化，并写测试与注释说明原因。

---

## 9. 异步任务（Celery）

### 9.1 配置

- Broker：Redis db 0；结果不落库（`task_ignore_result=True`），状态以数据库为准。
- 开发环境可 `CELERY_TASK_ALWAYS_EAGER` 同步执行（仅测试/调试）。
- 生产：单 worker 起步，按队列积压再扩容；不提前拆多队列。

### 9.2 任务规范

```python
@app.task(
    name="apps.ai.tasks.analyze_message",
    autoretry_for=(TransientAIError,),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
    acks_late=True,
    time_limit=120,
)
def analyze_message(message_id: int) -> None:
    ...
```

- 任务名使用完整路径，集中定义在 `apps/common/celery_names.py`；跨 app 触发使用 `send_task(name, args=...)`，避免 import 循环。
- 只传 ID/最小数据，不传 ORM 对象、凭证、大文本。
- 必须幂等：先查状态，已处理则直接返回；使用唯一约束兜底。
- 重试只针对瞬时错误（网络、429、5xx）；参数错误/权限错误不重试。
- `acks_late=True` + 幂等；`time_limit` 小于 worker 超时。
- 任务内捕获并记录业务失败，更新数据库状态；不要让异常吞掉导致状态永远 `processing`。
- 提供手动重试入口（管理命令或 API，P1）。
- 禁止在任务中启动长事务。

### 9.3 跨域协作

`external_messages` 入库后需要触发 `ai` 分析，但 `external_messages` 不 import `ai`：

```python
# apps/common/celery_names.py
ANALYZE_MESSAGE = "apps.ai.tasks.analyze_message"

# apps/external_messages/services.py（拆分后可移到 services/ingest.py）
from apps.common.celery_names import ANALYZE_MESSAGE
from config.celery import app

app.send_task(ANALYZE_MESSAGE, args=[message.id])
```

这样依赖方向保持 `ai → external_messages`，避免循环。

---

## 9.4 记忆候选提取 Worker（M1 无 Celery 方案）

M1 的候选提取不占用聊天请求线程，而是写入 `memory_extraction_jobs`，由独立管理命令处理：

```bash
python manage.py process_memory_extraction_jobs --once
python manage.py process_memory_extraction_jobs --loop --limit 20 --sleep 5
```

- 多 Worker 通过 `select_for_update(skip_locked=True)` 领取任务；PostgreSQL 9.5+ 支持。
- `processing` 超时由 `MEMORY_EXTRACTION_STALE_MINUTES` 回收为 `failed`。
- 失败记录在 job 的 `attempts/error_code`，受 `MEMORY_EXTRACTION_MAX_ATTEMPTS` 限制。
- 不引入 Celery/Redis 队列；未来替换 Worker 时保留 job 表与 enqueue 接口。

## 10. 日志

- 生产使用 JSON 结构化日志，至少包含：时间、级别、logger、message、request_id、user_id（哈希或内部 ID）、路径、状态码、耗时。
- 禁止记录：消息正文、AI Prompt/回复原文、Token、密码、API Key、平台 Secret、完整邮箱/手机号。
- 需要排查时记录长度、哈希、ID，不记录内容。
- 异常日志记录堆栈，但响应不返回堆栈。
- 日志级别：DEBUG（仅开发）、INFO（关键业务）、WARNING（可恢复异常）、ERROR（需处理）。
- 访问日志与业务日志分离；慢请求（>1s）单独记录。
- Sentry 可选；接入前确认数据脱敏配置。

---

## 11. 配置与环境变量

- 12-Factor：配置来自环境变量，代码中不硬编码环境差异。
- `config/settings/base.py` 放公共配置；`dev.py` / `prod.py` / `test.py` 覆盖差异。
- 使用 `django-environ`（或等价库）解析；缺失必填变量时启动失败。
- `.env` 不提交；`.env.example` 只放占位值。
- 生产强制：`DEBUG=False`、`SECRET_KEY` 随机、`ALLOWED_HOSTS` 明确、HTTPS 相关安全头开启。
- 数据库连接使用 `DATABASE_URL`；连接池按部署方式配置（PgBouncer 或应用内）。
- 不在代码中写 `if DEBUG` 以外的大量环境分支。

---

## 12. 依赖管理

- 运行依赖锁版本；禁止 `latest`。
- 开发依赖与生产依赖分离。
- 新增依赖前评估：维护活跃度、许可证、安全公告、包体积、是否已有等价能力。
- 不引入与 Django/DRF 重复的框架（如额外 API 框架、第二套 ORM）。
- AI SDK 优先使用 `openai` 兼容客户端（DeepSeek 兼容 OpenAI 协议），但必须封装在 `apps/ai/llm/`，业务层不直接 import。
- 升级依赖单独提交，附变更说明与测试结果。

---

## 13. 测试

### 13.1 工具与数据库

- `pytest` + `pytest-django` + `factory_boy` + `freezegun`（按需）。
- 测试数据库必须使用 PostgreSQL（JSONB、部分唯一索引、CHECK 约束与生产一致），**禁止用 SQLite 跑测试**。
- 外部调用全部 mock：DeepSeek、钉钉、飞书。
- 测试命名：`test_<behavior>_<condition>_<expected>` 或中文描述，保持一致。

### 13.2 必测内容

| 类型 | 覆盖 |
| --- | --- |
| Service | 正常路径、状态机非法转换、归属校验、事务回滚、重复幂等 |
| Selector | 用户隔离、过滤、排序、软删除过滤 |
| API | 认证、权限、参数校验、状态码、错误格式、分页 |
| 契约 | 响应字段与示例一致；新增字段不破坏旧字段 |
| AI | 结构化输出校验、重试上限、失败落库、成本记录（mock 客户端） |
| 平台适配器 | 验签、规范化、重复事件、异常映射（用录制的脱敏样本） |

### 13.3 覆盖率

- MVP 目标：Service/Selector/Serializer 核心逻辑 ≥ 70%，整体不设虚荣指标。
- 不以“覆盖率达标”替代对关键路径的断言。
- 禁止用 `# pragma: no cover` 大面积跳过。

---

## 14. 管理后台与运维

- Django Admin 仅内部使用，必须 `is_staff`；生产限制访问来源。
- 不展示平台凭证、Token、消息正文（除非排障确需且脱敏）。
- 列表页避免全表查询；必要时自定义 `get_queryset`。
- 提供最小健康检查：`GET /health/` 返回 `{"status":"ok"}`，不暴露版本、依赖详情。
- 管理命令（清理、重试）放 `apps/<app>/management/commands/`，必须支持 `--dry-run`。

---

## 15. 性能与可靠性

- 列表接口必须分页；索引覆盖查询条件。
- 批处理限制批量大小；AI 提取一次最多 10 条。
- 外部调用设置超时（连接 5s、读取 60s）与重试上限。
- 使用连接池；避免每请求新建客户端。
- 幂等与唯一约束优先于“先查后写”。
- 关键路径有降级：AI 失败不影响消息入库；平台失败不影响本地采集。

---

## 16. 反模式清单

- View 里写几百行业务逻辑、直接操作多个模型。
- Serializer 里调用 LLM 或平台 API。
- 在 `save()` / signal 中发网络请求。
- 用 `except Exception: pass` 吞错。
- 事务里调用 AI，导致长事务和锁等待。
- 忘记按用户过滤，造成越权。
- 手写 SQL 字符串拼接。
- 用 SQLite 跑测试，掩盖 PostgreSQL 约束问题。
- 把 Prompt 硬编码在 View 里。
- 未加超时/重试就调用外部服务。
- 迁移与模型不同步。
