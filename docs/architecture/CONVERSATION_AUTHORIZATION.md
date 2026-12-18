# 对话级数据授权架构（M7.2）

> 日期：2026-12-15
> 状态：已实现/已测试（后端 23 项授权/权限测试 + Android UI 自动化 + 隔离迁移；真实钉钉端到端标记 BLOCKED）
> 相关：[API §19](../api/API_CONVENTIONS.md) · [数据库 §14](../database/DATABASE.md) · [M7.2 报告](../integrations/M7_2_REAL_BUSINESS_LOOP_ACCEPTANCE_REPORT.md)

## 1. 设计目标

DWS 能够访问某会话不等于 MindFlow 已获得用户授权。本系统以 **用户 + 来源 + 稳定会话 ID** 为粒度，提供三层独立授权：采集（Android 本地）、上传（Android→后端）、AI 分析（后端→DeepSeek）。名称变化、重复名称、会话不可用均不改变会话 ID 权限；新会话默认未授权。

## 2. 状态与权限

- 授权状态：`unauthorized`（默认）/`authorized`/`paused`/`revoked`；可用性 `is_available` 独立，外部 effective status 在不可用时为 `unavailable`。
- 三层开关：`collection_enabled`、`upload_enabled`、`ai_analysis_enabled`，新会话/授权默认均为 false（grant 默认仅开启采集，上传/AI 需用户显式开启）。
- 有效性：`effective_collection = authorized & available & collection`；`effective_upload = effective_collection & upload`；`effective_ai = effective_upload & ai`。非法组合由后端 400 拒绝；关闭采集级联关闭上传/AI。
- 暂停保留配置但权限全部失效；撤销清空开关并需重新授权；同步失败仅记录同步状态，不影响授权状态。

## 3. 服务端强制点

1. **上传（ingest）**：`apps.external_messages.services.ingest_item` 对 `dingtalk`/`feishu` 在写库前校验 `is_upload_allowed`；不通过返回单条 `rejected/CONVERSATION_UNAUTHORIZED`，包括重复上报；其他补充渠道（通知/分享）不受会话授权限制。
2. **分析入队**：`m7.scheduler.schedule_for_message` / `schedule_analysis` / `schedule_run_for_context` 仅对 `is_ai_analysis_allowed` 的会话建/运行队列；手动触发接口返回 `403 CONVERSATION_PERMISSION_DENIED`。
3. **模型调用前后**：`m7.pipeline.run_analysis` 在加载上下文后、调用 LLM 前、事务持久化前再次校验权限；撤销/暂停/不可用/关闭 AI 时，`authorization` 服务主动将活跃 `AnalysisRun` 置为 `failed/CONVERSATION_PERMISSION_DENIED`，pipeline 拒绝调用模型或丢弃已返回结果（不落库洞察/候选/证据，不把消息标为已处理）。
4. **不可用/恢复**：`sync` 标记缺失会话 unavailable 并取消活跃 run；重新出现恢复原授权状态并记录审计；`complete=false` 的部分同步不会误标缺失会话。
5. **审计**：每次状态/开关/可用性变化写入事件（actor/before/after/reason/time），不包含消息正文或凭据；M7.3 起 before/after 额外包含 `effective_collection/effective_upload/effective_ai_analysis`。
6. **并发最终校验（M7.3 加固）**：授权变更（grant/pause/resume/revoke/update_permissions）与 `register_conversations` 在事务内 `SELECT ... FOR UPDATE` 锁定授权行；ingest 写入事务、AnalysisRun 调度创建事务与 pipeline 持久化事务均在同一授权行锁下重新校验权限，避免“检查通过后并发撤销”的竞态窗口。模型网络调用期间不持锁，调用前后分别校验。

## 4. Android 本地镜像与 Outbox

- Room `dws_conversations` 增加授权字段（version 3→4；迁移把所有既有会话重置为 unauthorized/enabled=0，不把历史本地开关当作上传/AI 同意）；`dws_outbox` 增加 `conversationId`。
- 读取 DWS 会话列表后调用 `/conversation-authorizations/sync` 注册（新会话未授权；按 DWS 实际列表传入 available），并用后端返回更新本地镜像。
- 授权/开关/暂停/恢复/撤销操作先请求后端，成功后再更新本地，失败展示错误且不改本地状态；后端为权威。
- 采集：`syncHistory`/实时订阅仅处理 `effective_collection=true` 会话；每页/每条消息再次检查，撤销期间停止继续读取。
- Outbox：仅在 `effective_upload=true` 时入队；上传执行前逐条重新校验；权限阻止的条目置 `blocked` 并显示计数；授权恢复后自动取消阻止并补传本地采集消息；服务端 `CONVERSATION_UNAUTHORIZED` 响应也会置 blocked 并刷新授权镜像。
- 撤销/暂停不删除本地已采集消息/后端历史数据；删除历史数据与撤销授权是独立操作。

## 5. 不覆盖的数据生命周期

| 操作 | 影响 |
| --- | --- |
| 暂停授权 | 停止采集/上传/分析，保留权限配置与全部历史数据 |
| 撤销授权 | 清空开关并停止上述动作，保留历史消息/洞察/任务/记忆（删除需独立操作） |
| 删除服务器消息 | 独立能力（本轮未新增自动删除） |
| 删除长期记忆 | 沿用 `apps.memory` 遗忘/归档生命周期，不等同于删除聊天记录 |

## 6. 安全与隐私边界

- 服务端 API 不信任客户端授权状态；所有查询按当前用户过滤，跨用户 404。
- 审计与可观测性统计不记录聊天正文、Token、API Key、密码。
- Android 登录 Token/刷新 Token 使用 Android Keystore AES/GCM（`TokenStore`）；DWS 原生桥凭据位于 App 私有目录 `filesDir/dws`（`config`/`keychain`），受 Android 应用沙箱保护但未额外使用 Keystore 包裹；迁移其 keychain 格式需与 DWS CLI 上游协同，本轮记录为已知安全加固项，不破坏现有 DWS 登录状态。
