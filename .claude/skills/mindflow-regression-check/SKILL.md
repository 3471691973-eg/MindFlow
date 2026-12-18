---
name: mindflow-regression-check
description: Repeatable MindFlow verification commands (backend tests/check/OpenAPI, isolated DB migration, Android wrapper build/tests) to reduce repetitive checking and token usage.
---

# MindFlow 回归与验证命令技能

按需组合以下命令，避免重复探索仓库结构。默认不 commit/push，不迁移开发数据库。

## 1. 本地 PostgreSQL

- 便携 PostgreSQL：`C:/Users/34716/.mindflow-tools/pgsql/bin/pg_ctl.exe -D "C:/Users/34716/.mindflow-tools/pgsql/data" -l "C:/Users/34716/.mindflow-tools/pgsql.log" start`
- 连接拒绝时先检查并启动；测试使用隔离 PostgreSQL 测试库。

## 2. 后端全量验证

```bash
cd backend
.venv/Scripts/python.exe -m pytest -q
.venv/Scripts/python.exe manage.py check
.venv/Scripts/python.exe manage.py makemigrations --check --dry-run
.venv/Scripts/python.exe manage.py openapi_snapshot --check
```

- 当前基线（M7.1）：pytest 收集数用 `--collect-only -q` 按文件计数；不删除/跳过测试。
- OpenAPI 快照更新：`python manage.py openapi_snapshot`（写入 `docs/api/openapi.yaml`，不要手改）。
- DeepSeek 真实调用评估仅限隔离数据库 + 合成数据：`DATABASE_URL=... python manage.py evaluate_m7_analysis --real --output <tmp>`；无 `--real` 会拒绝执行。未经授权不调用付费 API；绝不能把 Mock 结果写成真实模型验证。

## 3. 隔离数据库迁移验证

- 创建临时库（如 `mindflow_m7_mig_1`）后通过环境变量 `DATABASE_URL` 覆盖（不要打印密码）：
  - 旧状态迁移：`migrate external_messages 0002_messageinsight`、`migrate tasks 0002_task_ai_generated_task_client_request_id_and_more` 等。
  - 前向迁移到最新：`migrate --noinput`。
  - 回滚顺序：`migrate tasks 0002_...` → `migrate external_messages 0002_messageinsight` → `migrate projects zero`。
  - 重新迁移并校验旧数据、表、索引、约束。
- 未经用户明确批准不得对开发数据库执行 `migrate`。

## 4. Android 构建与单测

```bash
cd android
JAVA_HOME="C:/Program Files/Microsoft/jdk-21.0.9.10-hotspot" ./gradlew testDebugUnitTest assembleDebug --offline
```

- Gradle Wrapper 使用官方 `https://services.gradle.org/distributions/gradle-8.14.5-bin.zip`；不得引用本机绝对路径。
- 单测汇总：`grep -R "tests=" -h app/build/test-results/testDebugUnitTest/*.xml`。
- 真机验证见 `mindflow-device-verification` 技能。

## 5. 报告规则

- 区分 MOCK_TESTED / UNIT_TESTED / INTEGRATION_TESTED / REAL_DEEPSEEK_VERIFIED / REAL_DINGTALK_VERIFIED / DEVICE_TESTED / DATABASE_MIGRATION_VERIFIED / OPENAPI_VERIFIED / GRADLE_WRAPPER_VERIFIED / BLOCKED。
- 只记录实际执行结果；失败、阻塞、未验证项如实列出。
