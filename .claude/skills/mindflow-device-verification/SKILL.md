---
name: mindflow-device-verification
description: Reproducible Android device verification workflow for MindFlow (adb build/install/login/UI checks) including vivo IME text-input pitfalls and isolated backend setup.
---

# MindFlow Android 真机验证技能

用于 M7/M7.1 等需要真机或模拟器交互验收的任务，减少重复试错和 token 消耗。

## 1. 设备与构建

- adb 路径（本机）：`C:/Users/34716/AppData/Local/Android/Sdk/platform-tools/adb.exe`
- 检查设备：`adb devices`；先 `adb shell getprop ro.product.model` / `ro.build.version.release`。
- 构建连接本地后端 APK：`cd android && JAVA_HOME="C:/Program Files/Microsoft/jdk-21.0.9.10-hotspot" ./gradlew assembleDebug -PapiBaseUrl=http://127.0.0.1:8000/api/v1/`。
- 端口转发：`adb reverse tcp:8000 tcp:8000`（USB 断开后会丢失，重连/等待后可能失效；每次关键操作前用 `adb reverse --list` 检查并重加，否则 UI 会显示“无法连接后端”）。
- 安装前必须检查：版本/签名（`adb shell dumpsys package com.mindflow.app | grep versionName`，对比 `apksigner verify --print-certs`）。
- 只使用 `adb install -r` 覆盖安装保留数据；**禁止** `pm clear`、卸载、清除用户数据。若签名不一致则停止并报告。

## 2. 屏幕与 UI 自动化

- 唤醒/解锁：`adb shell input keyevent KEYCODE_WAKEUP`；`adb shell wm dismiss-keyguard`（不要尝试绕过锁屏密码）。
- 截图：`MSYS_NO_PATHCONV=1 adb exec-out screencap -p > /tmp/screen.png`（Git Bash 必须设置 `MSYS_NO_PATHCONV=1`，否则 `/sdcard` 会被转换路径）。
- UI dump：`MSYS_NO_PATHCONV=1 adb shell uiautomator dump /sdcard/window.xml`；在静态页面（工作台/任务/项目）可成功，优先用 dump 的 `bounds` 精确点击；若报 `could not get idle state`（Rive/持续动画页面常见），改用截图 + 固定坐标；截图显示 900x2000 时需乘 1.2 映射到 1080x2400 物理坐标。
- 点击：`MSYS_NO_PATHCONV=1 adb shell input tap X Y`。输入后必须截图确认字段内容，不要假设输入成功。

## 3. 登录输入避坑（本机 vivo 百度输入法）

- 默认 IME 为 `com.baidu.input_vivo/.ImeVivoService`，使用 `adb shell input text` / `input keyevent` 会进入拼音组合态，导致账号密码变成奇怪字符/登录失败。
- 推荐步骤：
  1. 先确认测试账号密码为纯小写+数字（可在隔离测试库中重设测试账号密码，不涉及真实用户）；每次安装 APK / 重启后 vivo 可能重新启用默认输入法，输入前先用 `adb shell ime list -s` 检查，有输出就先 disable。
  2. 临时禁用第三方 IME：`adb shell ime disable com.baidu.input_vivo/.ImeVivoService`；必要时再 `adb shell ime list -s` 确认。
  3. 点击输入框后使用 `adb shell input text "devicetest"` 或用字母 keycode 输入；每次截图确认。
  4. **禁用 IME 后不要发送 `KEYCODE_BACK`**：没有输入法消费返回键，会把 App 退到后台/其他应用；直接点击下一个输入框即可（输入框可正常获得焦点）。
  5. 验证结束后重新启用原 IME：`adb shell ime enable com.baidu.input_vivo/.ImeVivoService`（避免改变用户设备设置）。
- 密码框输入后应显示圆点；若字段仍保留旧内容，点击字段后发送 `KEYCODE_MOVE_END` + 多次 `KEYCODE_DEL` 清空。

## 4. 隔离后端用于真机联调

- 新建独立数据库（如 `mindflow_m7_device_1`），执行 `manage.py migrate --noinput`，**不要**迁移开发库或写入真实用户数据。
- 用临时启动脚本读取 `.env` 的 `DATABASE_URL` 并替换数据库名，后台启动 `manage.py runserver 127.0.0.1:8000 --noreload`；不要把密钥/密码打印到日志或命令输出。
- 种子数据使用合成消息，可用真实 DeepSeek 仅对合成消息运行 pipeline（需用户授权且成本受控）。
- 测试账号使用测试用户名/密码；不要读取或上传真实钉钉聊天以满足设备联调（除非任务明确授权且选择测试会话）。
- 设备上 DWS 页面可能保留真实已同步会话和待上传 Outbox（例如 65 条待上传）；**不要随意点击“上传/同步历史”**，这会把真实私聊内容发送到测试后端/第三方模型。先用隔离数据验收工作台；真实钉钉端到端需明确指定测试会话且最小化消息量。
- 验证完成后记录设备状态、截图路径、关键页面文本，并停止隔离后端、恢复 adb reverse/IME 设置。

## 5. 真机验收检查清单

- 工作台：加载/刷新/时间范围/今日摘要/重要信息/任务候选/风险/项目动态/分析状态/重试/证据详情。
- 候选操作：接受、编辑、忽略、查看证据、重复点击保护、失败提示与重试；操作后刷新确认后端状态一致。
- 任务页：只显示后端正式任务，支持筛选、详情、证据、创建、状态流转（开始/完成/取消）、刷新与错误状态。
- 项目页：只显示后端项目，支持刷新、新建、项目动态（洞察/候选/任务/证据）。
- 空数据、加载失败、网络异常均不得显示伪造样例数据。
