# ADR-0002: API 响应格式与 JWT 认证

- 状态：已确定
- 日期：2026-12-10
- 决策者：项目架构

## 背景

Android 与 Django 需要稳定的接口协作方式。常见方案包括 `{code, message, data}` 统一包裹 + 自定义 Token，或 HTTP 语义 + JWT。错误码、分页、令牌刷新需要明确。

## 决策

1. **成功响应不使用包裹**：2xx 直接返回资源或分页对象；错误统一为 `{"error": {code, message, details, request_id}}`。
2. **认证使用 JWT**（`djangorestframework-simplejwt`）：access 30 分钟、refresh 30 天、轮换 + 黑名单。
3. **分页使用 page/page_size**，响应 `count/next/previous/results`。
4. **版本放在 URL**：`/api/v1/`。

## 理由

- HTTP 状态码 + 稳定错误码比 `code: 0` 更符合 REST，减少客户端分支。
- 错误对象可携带字段校验详情与 request_id，便于排查。
- JWT 适合移动端无状态调用；refresh 轮换降低令牌泄露风险。
- URL 版本直观，便于网关与日志区分。
- page 分页对 MVP 足够，Android 实现简单；消息量增大后再评估游标分页。

## 后果

- 客户端必须区分 2xx/4xx/5xx 与 `error.code`，不能只解析 `code`。
- 不使用 Cookie，CSRF 面缩小；Admin 仍保留 Session + CSRF。
- 分页在超大数据量下可能变慢；届时新增游标分页并保留兼容。
- 令牌轮换要求客户端并发刷新必须单飞，已在 Android 规范中约束。

## 备选方案

- `{code, data, message}` 包裹：实现简单，但分页嵌套、HTTP 语义弱、易出现“HTTP 200 但业务失败”。
- Session + Cookie：移动端不合适，CSRF 处理复杂。
- OAuth2/OIDC：当前个人项目过重，未来接入第三方登录再评估。

## 复审条件

- 需要 Web 端同源 Cookie 认证。
- 需要第三方应用授权（OAuth2）。
- 消息量导致 page 分页性能不可接受。
