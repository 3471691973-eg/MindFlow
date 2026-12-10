# Git 规范

> 状态：已设计（2026-12-10）
> 场景：个人开发 + AI Agent 辅助 + 单仓库（Android + Backend）。
> 相关：[开发工作流](WORKFLOW.md) · [AGENTS.md](../../AGENTS.md)

---

## 1. 原则

1. **简单可执行**：不引入 Git Flow、不设 `develop/release/hotfix` 长期分支。
2. **`main` 始终可运行**：合并前必须通过测试；不把半成品长期留在 `main`。
3. **小步提交**：一个提交只做一件事，便于审查和回滚。
4. **敏感信息零容忍**：密钥、令牌、签名文件永不入库。
5. **Agent 默认不提交**：除非用户明确授权。

---

## 2. 分支策略

采用 **Trunk-based（轻量）**：

- `main`：唯一长期分支，保持可构建、可演示。
- 功能分支：从 `main` 创建，短期存在，合并后删除。
- 不设 `develop`、`release`、`hotfix` 长期分支。
- 紧急修复同样走功能分支 + PR（个人项目可自审，但保留记录）。

### 2.1 分支命名

```
<type>/<scope>-<short-description>
```

| type | 用途 | 示例 |
| --- | --- | --- |
| `feat` | 新功能 | `feat/backend-auth` |
| `fix` | 缺陷 | `fix/android-token-refresh` |
| `docs` | 文档 | `docs/api-contract` |
| `refactor` | 重构 | `refactor/messages-service` |
| `test` | 测试 | `test/task-extraction` |
| `chore` | 构建/依赖/杂项 | `chore/android-deps` |
| `security` | 安全修复 | `security/log-redaction` |

规则：

- 全小写，`kebab-case`，不超过 50 字符。
- scope 使用模块名：`android`、`backend`、`api`、`db`、`infra`、`docs`。
- 不使用个人姓名、日期、无意义编号（如 `test123`）。

---

## 3. Commit Message

遵循 **Conventional Commits**：

```
<type>(<scope>): <subject>

<body>

<footer>
```

### 3.1 type

| type | 含义 |
| --- | --- |
| `feat` | 新功能 |
| `fix` | 缺陷修复 |
| `docs` | 文档 |
| `style` | 格式（不影响逻辑） |
| `refactor` | 重构（不改变行为） |
| `perf` | 性能 |
| `test` | 测试 |
| `build` | 构建/依赖 |
| `ci` | CI 配置 |
| `chore` | 杂项 |
| `security` | 安全相关 |

### 3.2 scope

`android` / `backend` / `api` / `db` / `docs` / `infra` / `ai` / `integrations`。

### 3.3 subject

- 使用中文或英文均可，团队内保持一致；建议中文更清晰。
- 不超过 72 字符；不以句号结尾。
- 使用祈使/陈述语气：“增加登录接口”，而不是“增加了登录接口”。
- 说明“做了什么”，必要时 body 说明“为什么”。

### 3.4 示例

```
feat(backend): 增加 JWT 登录与刷新接口
fix(android): 修复并发 401 导致重复刷新令牌
docs(api): 补充消息上报幂等与错误码
refactor(backend): 将任务确认逻辑移入 Service
chore(android): 锁定 Compose BOM 版本
```

### 3.5 禁止

- `update`、`fix bug`、`修改`、`提交`、`111`。
- 一个提交混合 Android + 后端 + 文档的大改动（契约变更除外，需在 body 说明）。
- 提交生成文件、构建产物、`.env`、IDE 配置。
- 提交注释掉的代码、调试日志、临时开关。

---

## 4. Pull Request

### 4.1 要求

- 标题符合 Conventional Commits。
- 描述使用 `.github/pull_request_template.md`，写清真实验证结果。
- 单个 PR 尽量 ≤ 400 行有效改动；超过需说明原因。
- 契约/数据库变更必须单独标注，附兼容性与回滚说明。
- UI 变更附截图/录屏（脱敏）。
- 未验证项明确列出，不写“应该没问题”。

### 4.2 审查清单

- [ ] 是否符合任务范围，有无越界修改。
- [ ] 是否遵循分层与模块边界。
- [ ] API 字段/错误码/状态码是否与契约一致。
- [ ] 是否按用户隔离，跨用户是否 404。
- [ ] 是否有测试，测试是否真的覆盖行为。
- [ ] 是否泄露密钥/敏感日志。
- [ ] 数据库迁移是否安全、可回滚。
- [ ] 文档与状态是否更新。

### 4.3 合并

- 使用 **Squash merge**，保持 `main` 历史线性可读。
- 合并后删除功能分支。
- 合并前确保 CI（未来）通过；当前至少本地测试通过。
- 不直接 push 到 `main`（个人项目也建议遵守；紧急情况需记录原因）。

---

## 5. 版本标签

使用语义化版本：

```
v<major>.<minor>.<patch>
```

| 阶段 | 示例 | 含义 |
| --- | --- | --- |
| MVP 内部 | `v0.1.0-mvp1` | 可演示里程碑 |
| MVP 完成 | `v0.1.0` | 第一阶段验收 |
| 迭代 | `v0.2.0` | 新功能 |
| 修复 | `v0.1.1` | 兼容性修复 |

- 标签打在 `main` 上，附简短发布说明。
- 破坏性变更升 major（进入 1.x 后）。
- 预发布使用 `-alpha.N` / `-beta.N` / `-mvpN`。
- 标签不可移动；发现错误发新标签。

---

## 6. 敏感文件与 `.gitignore`

必须忽略：

- `.env`、`*.key`、`*.pem`、`*.p12`、`*.keystore`、`*.jks`
- `backend/.venv/`、`__pycache__/`、`backend/media/`、`backend/staticfiles/`
- `android/.gradle/`、`android/**/build/`、`android/local.properties`
- `.idea/`、`.vscode/`、`*.iml`
- 日志、覆盖率、测试产物、APK/AAB

必须保留：

- `android/gradle/wrapper/gradle-wrapper.jar` 与 `gradlew*`（`.gitignore` 已设例外）
- Room schema（`android/app/schemas/`）
- `.env.example`（仅占位值）
- 依赖锁文件（后端 requirements、Gradle 版本目录）

### 6.1 误提交密钥

1. 立即停止继续提交/推送。
2. 报告用户，撤销并轮换凭证（DeepSeek Key、数据库密码、平台 Secret）。
3. 清理 Git 历史（`git filter-repo`）需用户明确授权；不要自行强推。
4. 检查日志、备份、CI 是否已泄露。
5. 记录事件与处理结果。

**删除文件不等于密钥安全；必须轮换。**

---

## 7. AI Agent 的 Git 权限

- 默认：不 `commit`、不 `push`、不建 PR、不改远端、不执行破坏性命令。
- 用户授权提交时：
  - 只 add 任务相关文件；先展示 `git status` / `git diff --stat`。
  - 提交信息遵循本规范。
  - 不提交用户未确认的生成文件。
- 禁止：
  - `git reset --hard`、`git clean -fd`、`git checkout -- .` 等丢弃用户改动的命令。
  - 强制推送 `main`。
  - 修改已推送提交历史（除非用户明确要求且理解影响）。
  - 自动解决冲突后不报告。
- 提交前必须确认没有密钥和敏感数据。

---

## 8. 仓库初始化（待用户授权执行）

当前仓库尚无提交。建议首次提交：

```
chore(docs): 初始化 MindFlow 工程规范与文档骨架
```

只包含本次文档、规则、模板和 `.gitignore`，不包含任何业务代码或密钥。是否提交、何时提交由用户决定。
