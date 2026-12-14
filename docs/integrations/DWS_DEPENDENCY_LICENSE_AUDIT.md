# DWS 依赖与许可证审计（初版）

> 日期：2026-12-14
> 状态：初版静态审计；**未执行完整 SPDX/法务扫描**
> 上游：https://github.com/DingTalk-Real-AI/dingtalk-workspace-cli（commit `6d7c05c95429d3cbdfd95fa8afaeea5c975f6032`）

## 1. 结论

| 项 | 结论 |
| --- | --- |
| DWS 主体许可证 | Apache License 2.0 |
| 桥二进制 | 由 DWS 源码 + MindFlow `tools/dws_bridge` 构建；分发时需保留 DWS LICENSE/NOTICE |
| SafeChat | 仓库无 Android ABI；供应商库内嵌 OpenSSL；许可证/分发授权需供应商确认 |
| `aem-go-sdk` | 仓库 `third_party/aem-go-sdk` 有 README，未见独立 LICENSE；需确认 |
| Go 传递依赖 | 约 85 个模块；未逐项 SPDX 扫描 |
| Android NDK | 当前方案未使用；若转 AAR/JNI 需单独审计 NDK 许可 |

**不能因为许可证不清晰就忽略问题。**当前状态：初版审计，正式发布前必须完成法务/许可证确认。

## 2. 已确认

- DWS `LICENSE` 为 Apache License 2.0。
- `third_party/cobra/LICENSE.txt` 存在。
- `NOTICE` 说明 SafeChat 静态库内嵌 OpenSSL（Apache 2.0 + OpenSSL exception），归档由 SafeChat SDK 供应商提供。
- 仓库内 SafeChat 原生库目录：
  `darwin_amd64/arm64`、`linux_amd64/arm64`、`openharmony_arm64`、`windows_amd64/arm64`；**无 android_arm64**。

## 3. 未完成

1. 生成完整依赖树（Go modules）并逐项确认许可证。
2. 确认 SafeChat Android ABI 是否可合法获得、分发条款。
3. 确认 `aem-go-sdk` 许可证。
4. 确认桥二进制包含的第三方代码（OpenSSL、protobuf、websocket 等）通知义务。
5. APK/NOTICE 分发清单。
6. 若使用 Android NDK/gomobile，补充 NDK 许可证审计。

## 4. 体积与分发

- `libdwsbridge.so`：约 52.5MB（stripped）。
- APK（含 bridge）：约 55MB。
- 尚未抽取最小核心；完整 CLI 约 67MB（未 strip）。
- 分发前需评估体积、ABI 拆分、Play/企业分发政策。
