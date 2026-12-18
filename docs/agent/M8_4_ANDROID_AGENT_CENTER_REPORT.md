# M8.4 Android Agent Center 与人机协作报告

> 日期：2026-12-15
> 结论：**已实现并测试（8 Repository 测试 + 15 Compose UI 测试；Android 共 69 tests 通过；Debug/Release 构建成功）**；真机安装/交互未验证（BLOCKED/需用户授权，沿用 M7.3）。

## 1. 实现

- 网络层：`ApiDtos.kt` 新增 Agent DTOs（Run/Plan/Step/Event/Approval/Tool/ToolGrant/Policy/Profile/Overview/请求体）；`MindFlowApi.kt` 新增 `AgentApi`（overview/runs CRUD/actions/plan/events/approvals approve/reject/tools/grants/policy/kill-switch）并接入 `MindFlowApis.agent`（默认 null 保持既有测试兼容，`ApiFactory` 注入真实 Retrofit 接口）。
- Repository：`AgentRepository.kt`
  - 状态 `AgentUiState`（overview/policy/runs/selectedRun/selectedPlan/events/approvals/tools/grants/loading/refreshing/error/message/detailLoading/actionInFlight）。
  - `refresh` 拉取 overview/policy/runs/approvals/tools/grants；错误保留现状并提供重试。
  - `createRun`（目标非空校验、Idempotency-Key UUID、加载详情/计划/事件/列表）、`selectRun`、`selectPlanVersion`、cancel/pause/resume/replan、approve/reject（全局 action 串行防重复提交、刷新审批/详情/概览）、grant create/update/revoke、policy save、kill switch。
  - 所有权限/执行决定以服务端响应为准；客户端不做执行授权判定。
- ViewModel：`MindFlowViewModel` 暴露 `agent` 状态及 refresh/create/select/run actions/approve/reject/grant/policy/kill switch 转发方法。
- 应用接入：`MindFlowApplication` 创建 `AgentRepository`；`MindFlowApp` 抽屉新增 **Agent Center** 路由 `agent`，保留既有 M7 页面与演示页面行为不变。
- UI：`AgentCenterScreen.kt` 提供 `AgentCenterContent`（7 个标签页，横向可滚动标签 + 纵向滚动内容）：
  1. **首页**：Agent 状态/自主模式/Kill Switch、进行中/等待审批/已完成计数、刷新、创建目标、审批中心入口、最近运行（点击查看并切运行页）、最近失败与阻塞、待审批提示；loading/empty/error+重试。
  2. **新目标**：目标输入、Assist/Supervised/Autonomous、关联项目 ID（context_ref）、预算 4 字段；空白校验；创建中禁用按钮。
  3. **Plan Viewer**：版本切换 chips、目标摘要/预期结果/假设/步骤列表（标题、序号、工具、风险、状态、依赖、参数摘要、重试、错误）、空状态。
  4. **Run 详情**：状态/目标/模式/计划版本/风险/预算使用/错误/结果、取消原因输入、刷新/暂停/恢复/重新规划/取消运行（按状态启用禁用）、步骤进度、事件时间线。
  5. **Approval Center**：待审批列表/操作摘要/工具/运行与步骤/风险/原因/参数摘要/策略版本/过期时间；批准/拒绝（拒绝原因输入、高风险 L3 红色提示、忙碌禁用防重复提交）；空状态/错误。
  6. **Tool Permissions**：工具列表（用途/分类/风险/超时/审批要求）；未授权显示默认拒绝并可填写项目 ID/工作区/风险上限/审批模式后授权；已有授权显示启用/禁用/撤销、范围/风险/审批/有效期，支持禁用/启用、更新范围、撤销；已撤销隐藏操作按钮。
  7. **Agent Settings**：Agent 启用/停用、自主模式、风险策略、最大风险等级、允许工作区、预算/并发字段、主动执行开关、保存设置（version 更新）、Kill Switch 开启/关闭（状态与禁用控制，说明不删除历史）。
  - 全部使用现有 MindFlowTheme 组件（MindFlowCard/Chip/glassTextFieldColors 等）；无 AlertDialog 文本输入（避免 Robolectric dialog 空闲问题）。

## 2. 测试

- `AgentRepositoryTest.kt`（8 项，Robolectric + Fake AgentApi，无网络）：刷新加载、错误与重试、创建目标校验/幂等键/加载计划事件、重复提交阻塞（CompletableDeferred 验证仅 1 次调用）、运行操作更新详情、审批批准/拒绝与理由、授权创建/更新/撤销 + 策略保存 + Kill Switch、动作网络错误保留既有数据。
- `AgentCenterUiTest.kt`（15 项，Robolectric Compose UI，合成状态）：首页状态/计数/失败/导航/空态/错误重试/加载；目标创建参数/模式/预算与空白校验/忙碌禁用；Plan Viewer 步骤/依赖/版本切换/空态；Run 详情预算/错误/事件/暂停/重新规划/取消原因/恢复/完成禁用；审批卡片/批准/拒绝原因/忙碌禁用/空态；工具权限授权参数/范围解析/禁用/更新/撤销；设置保存/Kill Switch 开启/关闭。
- 全量 Android：**69 tests，0 failed**（21 既有 Compose UI + 15 Agent Compose UI + 8 Agent Repository + 7 DWS Repository + 18 既有纯 JVM/DTO/映射/Mock/格式测试）。
- 构建：`assembleDebug --offline` 成功；`assembleRelease --offline` 成功（R8 警告 Kotlin metadata 非致命）。
  - Debug APK：`android/app/build/outputs/apk/debug/app-debug.apk`（~54MB，debug 签名，versionName `0.9.3-rc.1` code 2），SHA-256 `0d74345ec75a31aa3be222bd7253f951d6fa257abc38bf1b329c9851a8c7bb61`。
  - Release APK：`android/app/build/outputs/apk/release/app-release-unsigned.apk`（~32MB，未签名，API Base URL 占位 `https://api.mindflow.invalid/api/v1/`，main network config 禁明文），SHA-256 `c6170c8f1cea9f9298b47bf4d132837ae177feeff44133d4c71c3f474b6cdafe`。
- 真机：未安装/未操作设备（沿用 M7.3 设备拒绝安装授权 `INSTALL_FAILED_ABORTED: User rejected permissions`；M8 未获真机授权，不卸载/清数据/绕过确认）；真机交互验证 **BLOCKED**。

## 3. 说明

- 任务书提到 Hilt；实际仓库未使用 Hilt（手动 DI in `MindFlowApplication`），M8 复用现有模式不引入 Hilt 以避免额外重构风险，已在 Baseline/Known Issues 记录。
- 实时刷新：当前采用拉取/手动刷新，不引入 SSE/WebSocket；状态以后端为准。
