# ADR-0008: Android 手机作为消息采集入口

- 状态：已修订（被 [ADR-0009](0009-dws-as-dingtalk-collection-core.md) 部分取代）
- 日期：2026-12-11
- 决策者：项目负责人 / AI Agent 协作
- 相关：[平台接入](../architecture/INTEGRATIONS.md) · [总体架构](../architecture/OVERVIEW.md) · [MVP 路线图](../MVP_ROADMAP.md) · [Android 规范](../development/ANDROID.md)

> **修订说明（2026-12-11）**：本 ADR 的“Android 是最终采集运行环境”仍然有效；但其中“仓库内不存在可迁移的钉钉读取实现”“Android 通知监听/分享是主要采集方式”的结论已被 [ADR-0009](0009-dws-as-dingtalk-collection-core.md) 修订。
>
> 正确结论：外部开源项目 **DWS**（DingTalk Workspace CLI，Go）已具备历史消息读取与实时订阅能力，是首选技术基础；Android 通知监听/系统分享降级为补充能力。阅读本 ADR 时，请以 ADR-0009 为准。
>
> **2026-12-14 补充**：DWS Android Spike 0–5 已部分完成（纯 Go 编译/真机、Mock、Keystore、Go 探针 IPC）；SafeChat/JNI/真实钉钉/前台服务仍未验证。详见 ADR-0009 §13 与 [Spike 报告](../development/DWS_ANDROID_SPIKE_REPORT.md)。

## 背景

2026-12-11 对仓库做了实际源码审计，结论如下：

1. **MindFlow 仓库内没有 DWS 代码**（当时只审计本仓库，误以为不存在外部项目）。
   - `backend/apps/integrations/`、`backend/apps/external_messages/`、`backend/apps/tasks/` 均只有 `apps.py`，没有模型、迁移、服务或 API。
   - 全仓库没有 `pywin32`、`uiautomation`、Windows API、DLL、桌面客户端 Hook、DingTalk 本地数据库读取等代码。
2. **Windows 在仓库中的角色仅是开发工具链**：后端 venv 激活、便携版 PostgreSQL、Qdrant Windows 二进制、Local Embedding 服务。没有任何 Windows 运行时采集逻辑。
3. **Android 当时只有骨架**：健康检查、五页面占位、Room 基础实体；没有 `NotificationListenerService`、没有 `collector/` 包、没有 WorkManager 依赖，Manifest 仅声明 `INTERNET`。
4. **当时错误结论**：“不存在可迁移的钉钉读取实现”。实际外部项目 DWS 已确认存在，见 [ADR-0009](0009-dws-as-dingtalk-collection-core.md)。

因此需要一条明确的架构决策，防止后续 Agent 继续把 PC / Windows 当作默认采集运行环境，或把“设计中的钉钉能力”误当作既有实现。

## 决策

1. **消息采集的运行环境是 Android 手机**，不是 PC / Windows。
2. **PC / Windows 仅用于开发**：运行 Django、Gradle 构建、本地 PostgreSQL / Qdrant / Embedding 服务、测试与文档。不得把 Windows 采集脚本作为产品运行路径。
3. **~~不假设存在可迁移的 PC 钉钉读取器~~** → **已修订（ADR-0009）**：外部项目 DWS（DingTalk Workspace CLI，Go）已确认存在，具备历史消息读取与实时订阅能力，是首选技术基础；不再按“从零设计通知监听”处理。PC/Windows 仍只是开发/DWS 研究环境。
4. **Android 采集以官方、用户可见、可撤销的能力为限**（**已由 ADR-0009 调整优先级**）：
   - **核心**：DWS 的历史消息读取 + 实时消息订阅，迁移/适配到 Android；
   - **补充**：`NotificationListenerService` 读取用户授权应用的通知文本；`ACTION_SEND` 系统分享，用户逐次确认；
   - 官方 Android SDK / 开放平台接口：仅在查证官方文档并完成真机/企业验证后接入；
   - 不使用无障碍自动化、Hook、Root、破解协议等非官方手段。
5. **采集范围由用户选择**：按来源包、群聊、私聊或会话标题建立允许列表；默认不采集任何第三方应用；用户可随时撤销授权并清理本地数据。
6. **通知监听不等于完整消息读取**：不能保证历史消息、不能保证所有消息、不能保证正文完整；产品文案与验收标准必须如实描述。
7. **后端契约保持稳定**：不因本决策修改既有 `/api/v1/` 接口。统一消息事件的缺口字段（如 `conversation_type`、`attachments`、`source_device`、`sync_status`）先记录在文档，确需落地时按契约变更流程处理。

## 理由

- **可行性（当时结论，已被 ADR-0009 修订）**：Android 通知监听与系统分享无需企业审批、可由个人用户授权完成；但 DWS 已提供历史/实时能力，通知监听只能作为补充。
- **合规与隐私**：用户主动授权、最小必要、可撤销，比桌面端读取客户端数据库或 Hook 更可控。
- **安全边界**：Android 不持有平台 Secret 与 DeepSeek Key；采集内容经后端统一处理。
- **成本**：现有后端契约已覆盖通知/分享上报的主要字段，可复用；无需为“PC 迁移”重写。
- **诚实性**：仓库没有 PC 实现，继续沿用 PC 假设会制造不存在的迁移工作与错误验收。

## 后果

- 文档与 Agent 规则必须明确“Android 是采集运行环境，Windows 只是开发环境”。
- M3 / M4 的验收以 Android 真机通知/分享为准；不得以 PC 脚本结果替代。
- M7 平台连接是增强能力，不是 M3 的前置条件；DWS / OpenAPI 能力未验证前不得写入产品承诺。
- 未来若引入官方 Android SDK，必须经适配器接口进入，不污染消息核心业务。
- 本决策不删除任何历史文档；旧 PC / Windows 描述保留为“已废弃假设”，并在相关文档标注。

## 备选方案

| 方案 | 结论 | 原因 |
| --- | --- | --- |
| 迁移原 PC 读取技术到 Android | 不适用 | 仓库内没有可审计的 PC 实现；无法评估可移植性 |
| 仅依赖钉钉开放平台 / DWS | 暂不作为主路径 | 能力、权限、企业审批均待验证；不能承诺读取私人聊天 |
| 无障碍服务 / Hook / Root 读取聊天界面 | 拒绝 | 非官方、违反平台条款、隐私与稳定性风险高 |
| 仅做系统分享 | 可行但覆盖不足 | 依赖用户每次主动操作，不能作为唯一入口 |
| Android 通知监听 + 系统分享 | **采用** | 用户授权、无需企业审批、与现有契约匹配；边界清晰 |

## 复审条件

出现以下任一情况时复审本决策：

- 钉钉官方发布可用的 Android 消息读取 SDK / 接口，并完成目标账号验证；
- 企业管理员授权路径可稳定读取目标会话，且合规评估通过；
- 用户明确要求支持 PC 端采集，并提供可审计的现有实现与授权依据；
- Android 通知监听在目标机型上被证明无法满足最小可用采集需求。
