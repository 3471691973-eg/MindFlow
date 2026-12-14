# 开发、联调、测试与交付流程

> 状态：已设计（2026-12-10）
> 适用：人类开发者与 AI Agent。
> 相关：[AGENTS.md](../../AGENTS.md) · [Git 规范](GIT.md) · [API 契约](../api/API_CONVENTIONS.md) · [MVP 路线图](../MVP_ROADMAP.md)

---

## 1. 角色与职责

| 角色 | 职责 |
| --- | --- |
| 项目所有者（用户） | 确认需求、范围、契约变更、验收；授权依赖/迁移/提交/部署 |
| 后端开发 / Agent | 契约实现、数据模型、服务、测试、部署准备 |
| Android 开发 / Agent | UI、ViewModel、数据层、采集、真机验证 |
| 审查者（可为另一 Agent） | 独立检查正确性、契约一致性、安全与测试证据 |

个人项目也保留“开发 → 审查”两步；审查可以由另一个上下文独立的 Agent 完成，避免自己批准自己。

---

## 2. 标准开发流程

```mermaid
flowchart LR
  A[需求理解] --> B[只读审计]
  B --> C[实施计划]
  C --> D{用户确认}
  D -->|是| E[更新契约]
  E --> F[后端实现]
  E --> G[Android 实现]
  F --> H[联合调试验证]
  G --> H
  H --> I[测试与审查]
  I --> J[文档与状态更新]
  J --> K[交付报告]
  D -->|否| B
```

### 2.1 需求理解

- 确认用户要解决的问题，而不是直接接受实现方案。
- 明确范围内/范围外、优先级、验收标准。
- 涉及外部平台时，先确认权限与能力是否具备。

### 2.2 只读审计

- 阅读相关文档与代码，检查已有实现、测试、迁移、依赖。
- 输出：现状、可复用部分、风险、缺失信息、建议方案。
- **L3 任务（契约/数据模型/平台接入）禁止跳过。**

### 2.3 实施计划

- 文件级改动清单。
- 契约影响（API/DB/配置）。
- 测试方式与回滚思路。
- 不做什么（防止范围膨胀）。

### 2.4 用户确认

- L3 必须等待明确确认。
- L2 建议确认，尤其涉及新依赖、迁移、平台权限。
- L0/L1 可直接执行。

### 2.5 编码

- 契约先行：先改 `docs/api/API_CONVENTIONS.md`，再写两端代码。
- 小步提交（在授权提交时）；不做顺手重构。
- 每完成一个可验证单元，先跑测试再继续。

### 2.6 联调与测试

- 后端接口测试 + 契约测试。
- Android 单元测试 + 真机验证。
- 错误路径、权限、离线、重复请求都要验证。
- 平台能力必须用真实账号或明确标注“未验证”。

### 2.7 审查

- 对照契约检查字段、状态码、错误码。
- 检查用户隔离、日志脱敏、密钥、软删除、迁移。
- 检查测试是否真的覆盖行为，而不是只跑通。
- 发现问题先修复再交付。

### 2.8 文档与交付

- 更新模块文档状态与已知问题。
- 更新 API/DB/架构/路线图（如适用）。
- 按 [AGENTS.md](../../AGENTS.md#14-交付报告格式) 输出交付报告。

---

## 3. 契约先行与并行开发

### 3.1 契约确定顺序

1. 产品确认功能与字段含义。
2. 后端起草契约（本文件 + 示例 JSON）。
3. Android 审核可用性（分页、空值、枚举、错误恢复）。
4. 双方确认后冻结为 `v1` 基线。
5. 任何变更走“契约变更流程”。

### 3.2 并行策略

```mermaid
flowchart LR
  Contract[冻结 API 契约] --> BE[后端实现 + 接口测试]
  Contract --> FE[Android DTO/Repository + Fake 数据]
  BE --> Mock[用契约示例做 Mock]
  Mock --> FE
  FE --> Joint[联调]
  BE --> Joint
  Joint --> Accept[验收]
```

- 后端未完成时，Android 用 **Fake Repository** 返回契约示例，先完成 UI 与状态流。
- 示例 JSON 是唯一 Mock 数据源，不在两端各自编造。
- 可选：使用 Prism/Mockoon 起本地 Mock 服务；不是 MVP 必需，优先 Fake Repository。
- 后端完成后，Android 只替换数据源实现，不改 UI/ViewModel 契约。

### 3.3 契约变更流程

1. 提出变更：字段、原因、兼容性影响。
2. 更新 `docs/api/API_CONVENTIONS.md` 与示例。
3. 更新后端 Serializer/测试。
4. 更新 Android DTO/映射/测试。
5. 标记 PR `api`，写明旧版本兼容策略。
6. 破坏性变更：升级 `/api/v2/` 或提供过渡期；不得静默改语义。

### 3.4 错误码统一

- 后端：`backend/apps/common/error_codes.py` 常量。
- Android：`core/network/ErrorCodes.kt` + 集中映射。
- 文档：API 契约错误码表。
- 新增/修改错误码必须三处同步；禁止客户端解析 `message`。

---

## 4. 本地开发环境

### 4.1 计划中的依赖

| 组件 | 用途 | 说明 |
| --- | --- | --- |
| Python 3.11.9 | 后端 | 虚拟环境隔离；Django 5.2 支持 3.11+ |
| PostgreSQL 16 | 数据库 | 测试也使用 PostgreSQL |
| Redis 7 | Celery broker + 缓存 | 本地可 Docker 启动 |
| JDK 17+（当前 21） | Android | SDK 36、真机/模拟器 |
| DeepSeek Key（可选） | 真实 AI 调用 | 未配置时使用 mock |

> 建议后续提供 `docker-compose.yml` 启动 PostgreSQL/Redis；当前**尚未创建**。

### 4.2 后端启动（骨架建立后）

```bash
cd backend
python -m venv .venv
# Windows Git Bash:
source .venv/Scripts/activate
pip install -r requirements/dev.txt
cp .env.example .env
python manage.py migrate
python manage.py runserver 0.0.0.0:8000
```

- 本地默认 `config.settings.dev`。
- 数据库连接必须是 PostgreSQL；不要用 SQLite 图省事。
- Celery 开发可 `CELERY_TASK_ALWAYS_EAGER=true` 同步执行，或单独启动 worker。

### 4.3 Android 连接后端

| 场景 | Base URL | 说明 |
| --- | --- | --- |
| 模拟器 | `http://10.0.2.2:8000/api/v1` | 宿主机 localhost |
| 真机（同一局域网） | `http://<开发机IP>:8000/api/v1` | 仅 debug，需放行防火墙 |
| 真机（USB） | `http://127.0.0.1:8000/api/v1` + `adb reverse tcp:8000 tcp:8000` | 推荐，避免暴露局域网 |
| 生产 | `https://<域名>/api/v1` | 必须 HTTPS |

- Base URL 通过 `BuildConfig` 注入，不在代码中写死。
- 明文 HTTP 仅 debug 允许；release 禁止。

### 4.4 环境矩阵

| 配置 | 开发 | 测试 | 生产 |
| --- | --- | --- | --- |
| 数据库 | 本地 PostgreSQL | 独立测试库 | 托管 PostgreSQL |
| Redis | 本地 | 本地/独立 | 独立实例 |
| DeepSeek | 开发 Key 或 mock | mock | 生产 Key |
| 平台 | 测试企业/沙箱 | mock | 真实企业 |
| 日志 | 控制台 DEBUG | INFO | JSON + 集中收集 |
| 密钥 | `.env` | 测试专用 | Secret Manager |

生产与开发数据严禁混用。

---

## 5. Mock 与联调

### 5.1 Fake 数据原则

- Mock 数据来自 API 契约示例，字段、枚举、错误码必须一致。
- 每个功能至少覆盖：成功、空态、校验错误、认证失败、服务端错误。
- Mock 不进入生产构建；通过 `debug` 源集或 DI 替换。

### 5.2 联调步骤

1. 后端 `/health/` 可访问。
2. 注册/登录成功，令牌可刷新。
3. Android 携带令牌访问 `/auth/me`。
4. 上报一条通知消息（`/messages/ingest`），列表可见，重复上报为 `duplicate`。
5. 触发任务提取，得到 `suggested` 任务。
6. App 确认任务 → `todo`；完成任务 → `done`。
7. 新增/编辑/删除记忆。
8. 系统分享 → 预览 → 上传。
9. 断开网络，验证 outbox 与重试。
10. 撤销通知权限，验证降级提示。

### 5.3 联调验收标准

- 所有请求/响应符合契约，无临时字段。
- 错误码与 UI 文案对应；不出现原始异常。
- 重复请求不产生重复数据。
- 跨用户访问返回 404。
- 真机后台/锁屏场景可复现并记录结果。

---

## 6. 测试流程

| 层级 | 后端 | Android |
| --- | --- | --- |
| 单元 | Service/Selector/Serializer | ViewModel/Repository/Mapper |
| 集成 | API + PostgreSQL + mock LLM | Repository + Room + MockWebServer |
| 契约 | 响应结构与示例一致 | DTO 反序列化示例 |
| 端到端 | 手工 API 流程 | 真机完整流程 |
| 平台 | 真实账号验证记录 | 通知/分享真机验证 |

规则：

- 测试失败必须修复或明确记录原因；禁止删除测试绕过。
- 外部服务一律 mock；真实调用需授权。
- 每个 bug 修复补回归测试。
- 测试结果写入交付报告，包含命令与输出摘要。

---

## 7. 部署流程（Linux + HTTPS）

### 7.1 目标形态

```text
Internet
  → Nginx (443, TLS)
    → Gunicorn (127.0.0.1:8000, Django WSGI)
      → PostgreSQL / Redis
  → Celery Worker（独立 systemd 服务）
```

### 7.2 发布步骤（骨架建立后验证）

1. 备份数据库。
2. 拉取指定版本代码（tag/commit）。
3. 创建/更新虚拟环境，安装锁定依赖。
4. 执行迁移（先确认迁移内容与回滚方案）。
5. `collectstatic`。
6. 重启 Gunicorn 与 Celery。
7. 健康检查 + 关键接口冒烟。
8. 观察日志与错误率。

### 7.3 Nginx / Gunicorn 要点

- TLS 证书自动续期；禁止弱协议。
- `client_max_body_size` 按上传限制设置。
- 代理超时大于 AI 接口超时（≥ 90s）。
- Gunicorn worker 数按 CPU/内存设置；MVP 2–3 个。
- 超时时间、日志格式、真实 IP 头统一配置。

### 7.4 回滚

- 优先前滚修复；确需回滚时：
  - 回滚代码到上一 tag。
  - 数据库迁移只有在**明确向后兼容**时才能回退；否则使用补偿迁移。
  - 恢复备份属于最后手段，必须评估数据丢失。
- 每次发布保留上一版本构建产物与环境变量快照（不含密钥明文）。

### 7.5 迁移与发布顺序

- 新增字段/表：先迁移，再发新代码（向后兼容）。
- 删除字段/表：先发停止使用的代码，下个版本再迁移删除。
- 不在应用启动时自动迁移。

---

### 7.6 记忆候选提取 Worker

M1 的 AI 候选提取不是同步请求的一部分。部署时必须单独运行管理命令 Worker：

```bash
cd /srv/mindflow/backend
.venv/bin/python manage.py process_memory_extraction_jobs --loop
```

- 使用 systemd 管理，停止发送 SIGTERM；崩溃留下的 processing 任务会超时恢复。
- 可用 `--once` 配合 systemd timer/cron；多 Worker 可并行。
- 未运行 Worker 时 job 保持 pending，不会丢失；不会导致聊天失败。

### 7.7 记忆体系的其他 Worker

除提取外，记忆体系还有三个 DB 队列 Worker，均使用 `SKIP LOCKED` 领取、幂等、超时回收：

```bash
python manage.py process_memory_operations --once     # Dreaming 产生的幂等操作
python manage.py run_memory_dreaming --once --enqueue # 定时 Dreaming（建议每日 03:30）
python manage.py sync_memory_vectors --once           # Qdrant 同步（需 MEMORY_VECTOR_ENABLED=true）
python manage.py reconcile_memory_vectors --dry-run   # 一致性检查/重建
```

- 建议全部用 systemd timer 以 `--once` 运行，避免多个常驻进程占用 4GB 内存。
- 向量/Embedding 不可用时记忆写入与聊天不受影响；任务保留待重试。
- 部署细节与 systemd 模板见 [MEMORY_DEPLOYMENT.md](MEMORY_DEPLOYMENT.md)。

## 8. 文档更新流程

代码变更后逐项检查：

| 变更 | 必更文档 |
| --- | --- |
| 新接口/字段/错误码 | `docs/api/API_CONVENTIONS.md` |
| 新表/字段/索引/迁移 | `docs/database/DATABASE.md` |
| 新模块/流程/依赖方向 | `docs/architecture/` |
| 技术选型 | `docs/decisions/` 新 ADR |
| 范围/优先级 | `docs/MVP_ROADMAP.md` |
| 模块进度/已知问题 | `docs/modules/<module>.md` + `INDEX.md` |
| 开发规则变化 | `AGENTS.md` / 本文件 / 相关规范 |

文档状态必须与实际一致；“已测试/已验收”必须有证据。

---

## 9. 缺陷处理流程

```text
发现 → 记录（现象/影响/复现步骤） → 定级
  → 只读定位 → 修复 + 回归测试 → 审查 → 更新模块文档
```

- P0（数据丢失、越权、崩溃、无法登录）：立即停止其他工作，优先修复。
- P1（核心功能不可用、明显错误）：当轮修复。
- P2（体验问题、边界情况）：记录，排期。
- 不把“已知问题”藏在聊天里；写入模块文档。

---

## 10. 完成定义（DoD）

一个功能只有满足以下条件才算交付：

- [ ] 契约已更新并实现，两端一致。
- [ ] 代码通过 lint/类型检查/测试。
- [ ] 关键路径在真机或真实环境验证。
- [ ] 无密钥、无敏感日志、无调试代码。
- [ ] 用户隔离、错误处理、幂等已验证。
- [ ] 模块文档状态与已知问题更新。
- [ ] 交付报告包含真实验证结果。
- [ ] 未执行的迁移/提交/部署已明确列出。

---

## 11. 第一阶段执行建议

按依赖顺序推进（详见 [MVP_ROADMAP.md](../MVP_ROADMAP.md)）：

1. 后端骨架 + 用户/认证 + 契约骨架。
2. Android 骨架 + 登录 + 导航。
3. 消息上报（通知/分享）+ 消息中心。
4. AI 对话。
5. 任务提取 + 任务管理（确认流程）。
6. 基础记忆。
7. 平台连接骨架与能力验证。
8. 真机联调、部署与验收。

每一步都可独立演示；不要等所有模块写完再联调。
