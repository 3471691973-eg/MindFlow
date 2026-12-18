# 模块：会话级数据授权（M7.2）

> 状态：已测试（后端 23 授权/权限测试 + 隔离迁移；Android 46 JVM/Compose UI 测试通过（含 7 Repository 权限测试）；真实钉钉端到端 BLOCKED；本轮真机重装被设备拒绝）
> 优先级：P0
> 负责人：Claude Code
> 最后更新：2026-12-15
> 相关：[架构](../architecture/CONVERSATION_AUTHORIZATION.md) · [API §19](../api/API_CONVENTIONS.md) · [数据库 §14](../database/DATABASE.md) · [M7.2 报告](../integrations/M7_2_REAL_BUSINESS_LOOP_ACCEPTANCE_REPORT.md)

## 1. 模块目标

让用户逐会话控制 MindFlow 的采集、上传、AI 分析三层权限，新会话默认未授权；服务端强制校验，撤销/暂停后阻止待上传 Outbox、待执行 AnalysisRun 与后续模型调用，并保留审计记录。

## 2. 功能范围

### 2.1 包含

- 模型：`ConversationAuthorization`（用户+来源+稳定会话 ID；状态 `unauthorized/authorized/paused/revoked` + `is_available` 计算 `unavailable`；三层开关）、`ConversationAuthorizationEvent` 审计。
- API：列表/详情/同步会话/修改开关/grant/pause/resume/revoke/审计事件。
- 服务端强制：ingest 会话上传校验、scheduler AI 授权过滤、pipeline 调模型前/持久化前校验、活跃 run 取消、不可用标记/恢复、撤销不删除历史。
- Android：Room 迁移 3→4（授权字段/Outbox conversationId，历史会话重置未授权）、后端同步/镜像、会话管理 UI（状态/权限开关/授权/暂停/恢复/撤销二次确认/同步状态/Outbox blocked 计数）、Outbox/采集/实时订阅三层本地门禁、服务端拒绝联动 blocked。
- 统计：`/messages/intelligence/observability` 用户维度授权/分析/候选/消息/同步指标（无正文）。
- 迁移准备：`manage.py migration_preflight` 只读预检、部署与回滚文档。

### 2.2 不包含

- 自动授权任何真实钉钉会话。
- 撤销时自动删除历史消息/洞察/任务/长期记忆（独立生命周期操作，本轮未新增）。
- DWS 凭据改为 Keystore 包裹（已记录风险与后续建议）。
- 真实钉钉端到端 AI 验收（需用户指定测试会话并授权；本轮 BLOCKED）。

### 2.3 前置条件

- 迁移 `external_messages.0004` 未应用到开发库；隔离库已通过前向/回滚/重迁验证。

## 3. 依赖关系

| 方向 | 依赖 | 说明 |
| --- | --- | --- |
| 上游 | M1 认证、M3 消息、M7 分析流水线、M6 记忆 | 复用现有模型/API/worker |
| 下游 | Android DWS 页面、智能工作台、任务/项目页 | 授权状态影响同步/上传/分析/展示 |

## 4. 数据模型

见 [数据库 §14](../database/DATABASE.md)。关键约束：唯一 `(user, source, conversation_id)`；权限链式一致；审计无正文。

## 5. API 接口

见 [API §19](../api/API_CONVENTIONS.md)：
`GET/POST /messages/conversation-authorizations` 相关路径（sync、detail、PATCH、grant/pause/resume/revoke）与 `/messages/conversation-authorization-events`、`/messages/intelligence/observability`。

## 6. 核心流程

```text
DWS 会话列表 -> Android sync -> 后端新建 unauthorized（新会话默认未授权）
用户授权 -> grant(collection=true) -> 用户逐层开启 upload / ai
采集：syncHistory/实时 -> 本地 canCollect（authorized+available+collection）
上传：Outbox执行前逐条 canUpload -> 后端 ingest 再次 is_upload_allowed
AI：手动/自动 scheduler is_ai_analysis_allowed -> pipeline LLM 前/持久化前再校验
撤销/暂停/关闭 AI -> 取消活跃 AnalysisRun；Outbox 置 blocked；历史数据保留
```

## 7. 异常与状态

| 场景 | 行为 |
| --- | --- |
| 未授权/暂停/撤销/不可用/未开上传时 ingest | 单条 rejected `CONVERSATION_UNAUTHORIZED`，不入库不排队 |
| 未授权 AI 触发分析 | `403 CONVERSATION_PERMISSION_DENIED` |
| 撤销/暂停取消活跃 run | `AnalysisRun.status=failed,error_code=CONVERSATION_PERMISSION_DENIED`；不标记消息失败 |
| 模型调用期间撤销 | 事务持久化前校验失败，不写洞察/候选/证据，消息保持 pending |
| 非法权限组合 | `400 VALIDATION_ERROR`，关闭采集级联关闭上传/AI |
| 历史会话本地迁移 | 全部重置为 unauthorized/0，不视为授权 |

## 8. 安全

服务端为权威；每项查询按用户隔离；跨用户授权 404；审计/指标不含正文；Outbox 在真正发送请求前检查；撤销后的待上传/待分析均被拦截；Android UI 明确区分授权状态与同步状态。

## 9. 测试

- 后端：`tests/test_m7_2_authorization.py`（9 项：同步默认未授权/保留状态/不可用恢复、权限组合矩阵与审计、未授权 ingest/AI off 不排队、撤销/暂停取消活跃 run、模型调用中撤销丢弃结果、不可用阻止权限、非会话渠道不受限、可观测性、迁移预检只读）。
- Android：`AndroidUiAutomationTest` 21 项（会话授权 UI/暂停恢复/撤销二次确认表单/不可用/撤销、工作台加载/空/错误重试/接受/忽略/编辑表单/证据/忙碌禁用、任务加载/空/错误/详情完成取消/新建表单、项目加载/错误重试/列表/动态证据/空）；`AuthorizationFormatTest` 3 项权限矩阵/标签/契约；其他既有单测。
- 全量：后端 243 项（含 23 项 M7.2/M7.3 授权/权限测试，含并发行锁，见 M7.3 安全报告）、Android 46 项（含 7 项 Repository 权限/重启测试）。

## 10. 已知问题与后续

- 真机重装本轮被设备拒绝（`INSTALL_FAILED_ABORTED: User rejected permissions`），无法完成本轮真机授权 UI 复验；使用 Robolectric Compose UI 自动化 + 后端隔离环境测试替代，标记 REAL_DEVICE_TESTED 部分受阻。
- DWS 本地 keychain 在 App 私有目录（非 Keystore 包裹）——记录为安全加固项。
- 撤销时自动删除历史数据未实现，需独立删除接口与级联策略。

## 11. 变更记录

| 日期 | 变更 | 验证 |
| --- | --- | --- |
| 2026-12-15 | 新增会话级三层授权、服务端强制、Android 会话管理/Outbox 门禁、审计/可观测性、迁移预检 | 后端/Android 全量测试通过；隔离迁移通过；真实钉钉闭环 BLOCKED |
