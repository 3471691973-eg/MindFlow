# 模块：用户认证（M1-A）

> 状态：已测试（后端）；Android 登录页已实现（未联调）
> 优先级：P0
> 最后更新：2026-12-10
> 相关：[API §8](../api/API_CONVENTIONS.md) · [数据库 users](../database/DATABASE.md) · [安全规范](../security/SECURITY.md)

## 1. 模块目标

为 AI 对话与长期记忆提供统一的用户身份，并建立所有业务数据的用户隔离基础。

## 2. 功能范围

包含：

- 用户名注册、密码确认、邮箱可选。
- 登录、JWT access/refresh、refresh 轮换与黑名单。
- 退出登录、`/auth/me/`。
- 登录/注册/刷新限流。
- 用户模型 username 迁移与 Admin。
- Android 登录/注册页、Keystore 加密 Token 存储、401 单飞刷新与退出登录。

不包含：

- 手机号/验证码、找回密码、邮箱验证、OAuth。

## 3. 数据与接口

- `users`：`username` 唯一登录标识；`email` 可选唯一；Django 密码哈希。
- 迁移：`users.0002_username_email`（当前开发库 0 用户；**尚未对开发库执行迁移**）。
- 接口：`register/`、`login/`、`token/refresh/`、`logout/`、`me/`。

## 4. 安全

- 登录失败统一 `AUTH_INVALID_CREDENTIALS`。
- refresh 轮换 + 黑名单；logout 只吊销 refresh，access 到期前仍有效。
- 客户端不能设置 `is_staff` / `is_superuser`。
- 所有业务查询按 JWT 当前用户过滤；跨用户 404。
- 限流：登录 5/min/IP，注册 3/hour/IP，刷新 10/min/用户。

## 5. 测试

`tests/test_auth.py`、`tests/test_users.py`：

- 注册成功/重复用户名/密码不一致/弱密码/权限字段注入。
- 登录成功/错误密码/未知用户统一错误。
- refresh 轮换与旧 refresh 失效、logout 黑名单、无效 refresh 幂等。
- 未登录访问、me、当前用户隔离、登录限流。
- 密码哈希与 username/email 规范化。

实际：后端全量 **156 passed**（2026-12-11；认证相关 18 个）。

## 6. 已知问题 / 待办

- 开发数据库尚未执行迁移；当前服务端登录接口在开发库不可用，测试库已通过。
- 未实现找回密码、邮箱验证、账号锁定、登录审计表。
- Android 登录页、Keystore Token 存储、401 自动刷新已实现；**尚未连接真实后端联调**（开发库未迁移，且需先启动 `runserver`）。
- Android 侧目前只保存单个会话的 conversation_id，未实现多账号切换。
- 真实攻击面需在 HTTPS 部署后复测。
