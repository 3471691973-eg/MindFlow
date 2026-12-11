package com.mindflow.app.data.mock

import com.mindflow.app.data.model.*
import java.time.Instant

private fun ago(minutes: Long): String =
    Instant.now().minusSeconds(minutes * 60).toString()

private var timelineSeq = 0

private fun timeline(
    minutes: Long,
    actor: String,
    action: String,
    detail: String? = null,
    tone: String = "default",
) = TimelineItem(
    id = "tl-${++timelineSeq}",
    time = ago(minutes),
    actor = actor,
    action = action,
    detail = detail,
    tone = tone,
)

private fun permissions(vararg extraGranted: String): List<PermissionItem> {
    val items = listOf(
        PermissionItem("read_repo", "读取授权仓库", "只读访问 aurora-pay 的代码与提交历史", true, RiskLevel.LOW),
        PermissionItem("write_workspace", "写入隔离工作区", "仅允许修改本任务专属工作区目录", true, RiskLevel.MEDIUM),
        PermissionItem("run_command", "执行白名单命令", "git / pytest / ruff 等只读或测试命令", true, RiskLevel.MEDIUM),
        PermissionItem("run_tests", "运行自动测试", "执行测试套件并回传日志与覆盖率", true, RiskLevel.LOW),
        PermissionItem("install_deps", "安装依赖", "允许修改虚拟环境与锁文件", false, RiskLevel.MEDIUM),
        PermissionItem("git_commit", "创建本地提交", "在工作区分支创建 commit（不会推送）", false, RiskLevel.HIGH),
        PermissionItem("push_remote", "推送远程分支", "默认禁止；需二次确认并记录审计", false, RiskLevel.HIGH),
        PermissionItem("deploy", "部署或迁移", "默认禁止，不属于开发任务授权范围", false, RiskLevel.HIGH),
    )
    return items.map { item ->
        if (item.key in extraGranted) item.copy(granted = true) else item
    }
}

private val refundImpacts = listOf(
    ImpactItem(
        id = "I-1", type = ImpactType.MODULE, name = "退款领域服务",
        path = "apps/refund/services.py", confidence = 0.97f,
        evidence = "RefundService.create_refund 是本次金额校验的直接修改点",
        relation = ImpactRelation.CONFIRMED,
    ),
    ImpactItem(
        id = "I-2", type = ImpactType.API, name = "POST /api/v1/refunds",
        path = "apps/refund/views.py", confidence = 0.86f,
        evidence = "接口参数新增 items 字段，需要保持 amount 可选兼容",
        relation = ImpactRelation.SUSPECTED,
    ),
    ImpactItem(
        id = "I-3", type = ImpactType.TEST, name = "退款接口测试",
        path = "tests/refund/test_refund_api.py", confidence = 0.92f,
        evidence = "测试覆盖整单退款断言，需要补充部分退款用例",
        relation = ImpactRelation.CONFIRMED,
    ),
    ImpactItem(
        id = "I-4", type = ImpactType.DECISION, name = "DR-012 · 可退金额口径",
        confidence = 0.88f,
        evidence = "可退金额 = 实付金额 - 已退金额，不含优惠券与运费",
        relation = ImpactRelation.CONFIRMED,
    ),
    ImpactItem(
        id = "I-5", type = ImpactType.TASK, name = "MF-1988 · 退款金额校验重构",
        confidence = 0.79f,
        evidence = "同一方法上的历史改动，新增 RefundAmountExceeded 异常",
        relation = ImpactRelation.CONFIRMED,
    ),
    ImpactItem(
        id = "I-6", type = ImpactType.FILE, name = "订单序列化器",
        path = "apps/order/serializers.py", confidence = 0.54f,
        evidence = "订单详情返回 refundable_amount，可能受口径调整影响",
        relation = ImpactRelation.PENDING,
    ),
)

private val refundMemories = listOf(
    MemoryRef("M-001", "退款金额校验以实付金额为准，优惠券金额不计入可退金额。", "GitHub PR #254 · 评审记录", 0.96f),
    MemoryRef("M-005", "旧接口 POST /api/v1/refunds 默认整单退款，第三方调用方仍在使用。", "代码注释 + 调用方统计", 0.9f),
    MemoryRef("M-011", "Aurora 使用 Git Worktree 隔离任务，工作区位于 D:\\worktrees\\aurora。", "项目配置", 0.85f),
)

private val refundDiff = """
diff --git a/apps/refund/services.py b/apps/refund/services.py
index 3c91f2a..8d4e6b1 100644
--- a/apps/refund/services.py
+++ b/apps/refund/services.py
@@ -84,11 +84,31 @@ class RefundService:
-    def create_refund(self, order: Order, amount: Decimal) -> Refund:
-        if amount > order.paid_amount:
+    def create_refund(
+        self,
+        order: Order,
+        amount: Decimal | None = None,
+        items: list[RefundItemInput] | None = None,
+    ) -> Refund:
+        if items:
+            amount = sum(item.amount for item in items)
+        if amount > order.refundable_amount:
             raise RefundAmountExceeded(
-                f"refund amount {amount} exceeds paid amount"
+                f"refund amount {amount} exceeds refundable amount"
             )
-        refund = Refund.objects.create(order=order, amount=amount)
+        refund = Refund.objects.create(
+            order=order, amount=amount,
+            source=RefundSource.PARTIAL if items else RefundSource.FULL,
+        )
+        if items:
+            RefundItem.objects.bulk_create(
+                [RefundItem(refund=refund, **item.dict()) for item in items]
+            )
         return refund
""".trimIndent()

private val completedTests = listOf(
    TestResult("test_duplicate_refund_callback_is_idempotent", "tests/payment/test_refund_callback.py", "passed", 0.38),
    TestResult("test_refund_success_callback", "tests/payment/test_refund_callback.py", "passed", 0.31),
    TestResult("test_refund_ledger_entry_unique", "tests/ledger/test_entries.py", "passed", 0.44),
    TestResult("test_reconcile_after_duplicate_callback", "tests/ledger/test_reconcile.py", "passed", 1.12),
    TestResult("test_refund_currency_zero_decimal", "tests/refund/test_refund_api.py", "skipped", 0.0, "灰度开关未开启"),
)

object MockData {

    val project = Project(
        id = "aurora",
        name = "Aurora 支付平台",
        repo = "lin/aurora-pay",
        stack = listOf("Django 5.0", "DRF", "MySQL 8", "Redis", "pytest"),
        branch = "feat/refund-partial",
        progress = 68,
        lastWorked = ago(12),
    )

    val tasks: List<Task> = listOf(
        Task(
            id = "MF-2041",
            title = "退款模块支持按商品部分退款",
            summary = "钉钉需求变更：退款页支持勾选商品明细进行部分退款，累计退款金额不得超过可退金额；旧版整单退款接口需保持兼容。",
            project = "Aurora 支付平台",
            repo = "lin/aurora-pay",
            status = TaskStatus.RUNNING,
            priority = Priority.P0,
            risk = RiskLevel.HIGH,
            source = SourceType.DINGTALK,
            sourceLabel = "钉钉 · 产品-退款需求群",
            sourceDetail = "@林深 部分退款这周必须上，财务已经确认口径",
            createdAt = ago(48),
            updatedAt = ago(1),
            dueAt = Instant.now().plusSeconds(86_400).toString(),
            targetDevice = "Windows Worker",
            plan = listOf(
                PlanStep("p1", "解析需求差异与验收条件", "对比 v2.3 与 v2.4 退款需求，提取 4 项验收条件", "done"),
                PlanStep("p2", "检索项目上下文与历史决策", "召回 12 条相关记忆，命中 3 个历史任务", "done"),
                PlanStep("p3", "影响分析并生成执行计划", "识别 8 个影响候选项，其中 5 项有直接证据", "done"),
                PlanStep("p4", "用户授权执行范围", "已授权：工作区写入、白名单命令、测试运行", "done"),
                PlanStep("p5", "在隔离工作区实现部分退款", "新增 RefundItem 输入，保持旧参数兼容", "running"),
                PlanStep("p6", "运行回归测试并收集证据", "pytest + ruff，回传 diff 与产物摘要", "pending"),
                PlanStep("p7", "等待用户审核并更新记忆", "审核通过后写入项目记忆，默认不提交", "pending"),
            ),
            impacts = refundImpacts,
            permissions = permissions(),
            timeline = listOf(
                timeline(48, "Android 通知", "捕获钉钉群消息", "来源：产品-退款需求群，已按授权脱敏", "info"),
                timeline(47, "Event Hub", "标准化为事件 EVT-771", "与 GitHub Issue #482 为同一需求"),
                timeline(45, "Context Engine", "关联 Aurora 支付平台", "依据：仓库名、退款模块、发言人项目归属"),
                timeline(40, "Change Analyzer", "生成需求差异", "新增按商品明细退款"),
                timeline(30, "林深", "授权执行", "工作区写入 + 测试运行，未授权 push", "success"),
                timeline(8, "worker-win-01", "开始隔离执行", "工作区 D:\\worktrees\\aurora\\MF-2041", "info"),
            ),
            memories = refundMemories,
            execution = Execution(
                workerId = "worker-win-01",
                workerName = "Windows Worker · 工作站",
                workspace = "D:\\worktrees\\aurora\\MF-2041",
                branch = "feat/refund-partial",
                startedAt = ago(8),
                progress = 62,
                logs = listOf(
                    ExecutionLog(ago(8), "cmd", "\$ git worktree add D:\\worktrees\\aurora\\MF-2041 -b feat/refund-partial"),
                    ExecutionLog(ago(8), "success", "✓ 工作区已隔离，仅挂载授权仓库 aurora-pay"),
                    ExecutionLog(ago(7), "info", "collected 26 items"),
                    ExecutionLog(ago(6), "success", "18 passed, 3 skipped in 12.84s"),
                    ExecutionLog(ago(2), "info", "正在应用序列化器补丁，保持旧接口 amount 字段兼容…"),
                ),
                diff = refundDiff,
                stats = ExecutionStats(files = 3, additions = 57, deletions = 5, tests = 26, passed = 25),
            ),
            requirementChange = RequirementChange(
                before = "整单退款：退款金额等于订单实付金额，一次退完。",
                after = "按商品部分退款：可勾选多个商品与数量，累计退款金额不得超过可退金额；旧接口零破坏。",
                summary = "新增明细级退款能力，金额校验口径由 paid_amount 改为 refundable_amount。",
            ),
        ),
        Task(
            id = "MF-2039",
            title = "退款回调重复通知导致重复入账",
            summary = "财务告警：支付渠道重复推送退款成功回调时，系统生成了两条账务流水。需要基于 event_id 增加幂等处理。",
            project = "Aurora 支付平台",
            repo = "lin/aurora-pay",
            status = TaskStatus.WAITING_REVIEW,
            priority = Priority.P0,
            risk = RiskLevel.HIGH,
            source = SourceType.ANDROID,
            sourceLabel = "Android 通知 · 财务告警机器人",
            sourceDetail = "对账任务发现 1 笔退款生成 2 条流水（金额 ¥299.00）",
            createdAt = ago(180),
            updatedAt = ago(6),
            targetDevice = "Windows Worker",
            plan = listOf(
                PlanStep("p1", "定位重复入账路径", "复现渠道重试回调，确认 ProcessedEvent 缺失", "done"),
                PlanStep("p2", "设计幂等键与事务边界", "event_id + source 唯一键，同一事务内处理", "done"),
                PlanStep("p3", "实现幂等拦截并补充测试", "新增重复回调用例，验证流水仅一条", "done"),
                PlanStep("p4", "回归测试与证据收集", "26 项测试通过，回传 diff 与覆盖率", "done"),
                PlanStep("p5", "等待用户审核", "不自动提交；审核通过后更新项目记忆", "running"),
            ),
            impacts = listOf(
                ImpactItem("I-1", ImpactType.MODULE, "支付回调处理", "apps/payment/callbacks.py", 0.96f, "退款回调缺少幂等检查，事务内直接 mark_success", ImpactRelation.CONFIRMED),
                ImpactItem("I-2", ImpactType.TEST, "退款回调测试", "tests/payment/test_refund_callback.py", 0.91f, "复现用例：同一 event_id 连续回调两次", ImpactRelation.CONFIRMED),
                ImpactItem("I-3", ImpactType.MODULE, "账务流水服务", "apps/ledger/services.py", 0.72f, "重复入账的直接后果，本次不改动该模块", ImpactRelation.SUSPECTED),
                ImpactItem("I-4", ImpactType.TASK, "MF-1980 · 支付回调幂等加固", null, 0.83f, "历史任务只处理了支付成功回调", ImpactRelation.CONFIRMED),
            ),
            permissions = permissions(),
            timeline = listOf(
                timeline(180, "Android 通知", "捕获财务告警", "对账任务发现重复流水", "warn"),
                timeline(150, "Agent Planner", "生成修复计划", "仅修改回调处理与测试"),
                timeline(112, "worker-win-01", "开始执行", "工作区已隔离", "info"),
                timeline(70, "worker-win-01", "执行完成", "26 项测试通过", "success"),
                timeline(6, "系统", "进入待审核", "等待用户审核执行结果", "warn"),
            ),
            memories = refundMemories,
            execution = Execution(
                workerId = "worker-win-01",
                workerName = "Windows Worker · 工作站",
                workspace = "D:\\worktrees\\aurora\\MF-2039",
                branch = "fix/refund-callback-idempotency",
                startedAt = ago(112),
                finishedAt = ago(70),
                progress = 100,
                logs = listOf(
                    ExecutionLog(ago(112), "cmd", "\$ git worktree add D:\\worktrees\\aurora\\MF-2039"),
                    ExecutionLog(ago(110), "warn", "FAILED test_duplicate_refund_callback_is_idempotent"),
                    ExecutionLog(ago(104), "info", "已复现：重复回调生成 2 条 LedgerEntry"),
                    ExecutionLog(ago(100), "info", "应用幂等补丁：ProcessedEvent(event_id, source)"),
                    ExecutionLog(ago(92), "success", "26 passed, 1 skipped in 21.30s"),
                    ExecutionLog(ago(70), "success", "✓ 执行证据已打包：diff / 测试日志 / 覆盖率"),
                ),
                tests = completedTests,
                artifacts = listOf(
                    Artifact("task.diff", "diff", "4.2 KB"),
                    Artifact("pytest.log", "log", "18.6 KB"),
                    Artifact("execution-report.md", "report", "3.1 KB"),
                ),
                stats = ExecutionStats(files = 2, additions = 19, deletions = 0, tests = 26, passed = 26),
            ),
        ),
        Task(
            id = "MF-2042",
            title = "结算页优惠券叠加展示异常",
            summary = "客户反馈：同时使用两张优惠券时，结算页仍按单张最大优惠计算，导致折后价偏高。需要确认叠加规则后修复展示逻辑。",
            project = "Aurora 支付平台",
            repo = "lin/aurora-pay",
            status = TaskStatus.WAITING_CONFIRMATION,
            priority = Priority.P1,
            risk = RiskLevel.MEDIUM,
            source = SourceType.ANDROID,
            sourceLabel = "Android 通知 · 钉钉客服群",
            sourceDetail = "客户上传截图：两券叠加未生效，实付价高 ¥10.00",
            createdAt = ago(34),
            updatedAt = ago(9),
            targetDevice = "Windows Worker",
            plan = listOf(
                PlanStep("p1", "解析异常复现条件", "两张满减券同时满足门槛，当前取最大面额", "done"),
                PlanStep("p2", "核对优惠叠加规则", "检索到 M-012：最多叠加 2 张平台券", "done"),
                PlanStep("p3", "修改结算汇总逻辑", "累加已核销券金额，不超过订单小计", "pending"),
                PlanStep("p4", "补充叠加场景测试并验证", "新增 3 个用例，覆盖超限与单券降级", "pending"),
            ),
            impacts = listOf(
                ImpactItem("I-1", ImpactType.MODULE, "结算汇总选择器", "apps/checkout/selectors.py", 0.94f, "build_checkout_summary 使用 max() 计算折扣", ImpactRelation.CONFIRMED),
                ImpactItem("I-2", ImpactType.TEST, "结算页测试", "tests/checkout/test_coupon_stack.py", 0.81f, "缺少双券叠加用例", ImpactRelation.CONFIRMED),
                ImpactItem("I-3", ImpactType.API, "GET /api/v1/checkout/summary", null, 0.68f, "返回结构新增 discount 与 stackable 字段", ImpactRelation.SUSPECTED),
                ImpactItem("I-4", ImpactType.DECISION, "M-012 · 优惠券叠加规则", null, 0.76f, "最多叠加 2 张平台券，互斥券不可叠加", ImpactRelation.CONFIRMED),
            ),
            permissions = permissions(),
            timeline = listOf(
                timeline(34, "Android 通知", "捕获客服群反馈", "含客户截图", "info"),
                timeline(33, "Event Hub", "去重匹配 EVT-773", "与 GitHub Issue #486 为同一问题"),
                timeline(18, "Agent Planner", "生成执行计划", "涉及 1 个模块、1 个接口、3 个测试"),
                timeline(9, "Permission Engine", "标记中风险", "接口返回结构变化需确认", "warn"),
            ),
            memories = listOf(
                MemoryRef("M-012", "同一订单最多叠加 2 张平台券，折扣金额不超过订单小计。", "产品规则文档 v3.2", 0.76f),
                MemoryRef("M-014", "结算页接口被小程序、H5 与 App 三端共用，字段变更需向后兼容。", "代码审查记录", 0.92f),
            ),
        ),
        Task(
            id = "MF-2043",
            title = "requests 依赖安全升级至 2.32",
            summary = "安全扫描发现 requests 2.31.0 存在 CVE-2026-31842。计划在隔离环境升级依赖并运行全量测试。",
            project = "Aurora 支付平台",
            repo = "lin/aurora-pay",
            status = TaskStatus.WAITING_CONFIRMATION,
            priority = Priority.P1,
            risk = RiskLevel.MEDIUM,
            source = SourceType.GITHUB,
            sourceLabel = "GitHub · Dependabot",
            sourceDetail = "Security advisory GHSA-9x4f-2m8q-7c1v",
            createdAt = ago(240),
            updatedAt = ago(26),
            targetDevice = "Windows Worker",
            plan = listOf(
                PlanStep("p1", "确认受影响调用范围", "全仓库检索 requests 直接与传递依赖", "done"),
                PlanStep("p2", "升级依赖并锁定版本", "修改 requirements.txt，生成锁文件", "pending"),
                PlanStep("p3", "运行全量回归测试", "pytest 全量 + ruff 静态检查", "pending"),
            ),
            impacts = listOf(
                ImpactItem("I-1", ImpactType.FILE, "依赖清单", "requirements.txt", 0.99f, "requests==2.31.0 → 2.32.4", ImpactRelation.CONFIRMED),
                ImpactItem("I-2", ImpactType.MODULE, "第三方支付客户端", "apps/payment/clients/*.py", 0.84f, "5 个文件直接调用 requests.Session", ImpactRelation.CONFIRMED),
                ImpactItem("I-3", ImpactType.TEST, "支付客户端测试", "tests/payment/test_clients.py", 0.71f, "使用 responses mock，需确认版本兼容", ImpactRelation.SUSPECTED),
            ),
            permissions = permissions("install_deps"),
            timeline = listOf(
                timeline(240, "GitHub", "收到 Dependabot 安全告警", "CVE-2026-31842 · 中危", "warn"),
                timeline(60, "Agent Planner", "生成升级计划", "依赖安装权限需要用户确认"),
                timeline(26, "Permission Engine", "标记中风险", "依赖变更可能影响运行时行为", "warn"),
            ),
            memories = listOf(
                MemoryRef("M-020", "支付客户端锁定了 requests 的 Session 配置，升级后需验证连接池与重试策略。", "技术决策 DR-019", 0.89f),
            ),
        ),
        Task(
            id = "MF-2035",
            title = "支付回调签名校验升级",
            summary = "渠道方通知旧版 MD5 签名将于下月停用，需要迁移到 HMAC-SHA256，并保留双签名过渡期。",
            project = "Aurora 支付平台",
            repo = "lin/aurora-pay",
            status = TaskStatus.UNDERSTANDING,
            priority = Priority.P1,
            risk = RiskLevel.HIGH,
            source = SourceType.GITHUB,
            sourceLabel = "GitHub · Issue #491",
            sourceDetail = "渠道开放平台公告：2027-01-15 起停用 MD5 签名",
            createdAt = ago(90),
            updatedAt = ago(22),
            targetDevice = "云端中枢",
            plan = listOf(
                PlanStep("p1", "解析渠道公告与迁移要求", "读取公告、示例签名与验签文档", "running"),
                PlanStep("p2", "定位现有签名校验调用点", "检索支付回调与主动查询链路", "pending"),
                PlanStep("p3", "生成迁移计划与风险评估", "双签名过渡、回滚方案与观测指标", "pending"),
            ),
            permissions = permissions(),
            timeline = listOf(
                timeline(90, "GitHub", "收到 Issue #491", "渠道方 @ 了仓库维护者", "info"),
                timeline(89, "Context Engine", "关联 Aurora 支付平台", "支付回调 · 签名校验"),
                timeline(22, "Memory Engine", "检索历史签名决策", "正在召回中…"),
            ),
            memories = listOf(
                MemoryRef("M-022", "渠道回调用 MD5(order_id + amount + key) 验签，key 存于环境变量。", "代码注释", 0.94f),
            ),
        ),
        Task(
            id = "MF-2028",
            title = "对账报表时区偏移 8 小时",
            summary = "每日对账报表的日期分组使用 UTC 时区，导致亚洲区交易被归入前一天。修复尝试因测试断言失败而中止，等待人工决策。",
            project = "Aurora 支付平台",
            repo = "lin/aurora-pay",
            status = TaskStatus.FAILED,
            priority = Priority.P1,
            risk = RiskLevel.MEDIUM,
            source = SourceType.ANDROID,
            sourceLabel = "Android 通知 · 财务告警机器人",
            sourceDetail = "对账日报连续 3 天出现日期错位",
            createdAt = ago(1500),
            updatedAt = ago(360),
            targetDevice = "Windows Worker",
            plan = listOf(
                PlanStep("p1", "定位时区转换逻辑", "报表聚合使用 TruncDate 默认 UTC", "done"),
                PlanStep("p2", "改为按 Asia/Shanghai 分组", "使用 TruncDate 的 tzinfo 参数", "done"),
                PlanStep("p3", "运行回归测试", "测试断言仍按 UTC 写死，3 项失败", "failed"),
            ),
            impacts = listOf(
                ImpactItem("I-1", ImpactType.MODULE, "对账报表聚合", "apps/report/reconciliation.py", 0.93f, "日期截断使用默认 UTC 时区", ImpactRelation.CONFIRMED),
                ImpactItem("I-2", ImpactType.TEST, "报表测试", "tests/report/test_reconciliation.py", 0.87f, "3 个断言硬编码 UTC 日期", ImpactRelation.CONFIRMED),
            ),
            permissions = permissions(),
            timeline = listOf(
                timeline(1500, "Android 通知", "捕获对账告警", "日期错位连续出现", "warn"),
                timeline(1400, "worker-win-01", "开始执行", "工作区已隔离"),
                timeline(1360, "worker-win-01", "执行失败", "3 项测试断言失败，已停止", "danger"),
                timeline(360, "系统", "保留失败证据", "不自动重试，等待人工判断", "warn"),
            ),
            execution = Execution(
                workerId = "worker-win-01",
                workerName = "Windows Worker · 工作站",
                workspace = "D:\\worktrees\\aurora\\MF-2028",
                branch = "fix/reconcile-timezone",
                startedAt = ago(1400),
                finishedAt = ago(1360),
                progress = 100,
                logs = listOf(
                    ExecutionLog(ago(1400), "cmd", "\$ git worktree add D:\\worktrees\\aurora\\MF-2028"),
                    ExecutionLog(ago(1380), "error", "FAILED test_daily_reconciliation_groups_by_local_date"),
                    ExecutionLog(ago(1370), "error", "AssertionError: expected 2026-12-07, got 2026-12-06"),
                    ExecutionLog(ago(1360), "warn", "✋ 已停止执行，未自动重试；测试快照需要人工更新"),
                ),
                tests = listOf(
                    TestResult("test_daily_reconciliation_groups_by_local_date", "tests/report/test_reconciliation.py", "failed", 0.51, "expected 2026-12-07, got 2026-12-06"),
                    TestResult("test_monthly_totals_match_ledger", "tests/report/test_reconciliation.py", "failed", 0.47),
                    TestResult("test_report_row_count", "tests/report/test_reconciliation.py", "passed", 0.22),
                ),
                stats = ExecutionStats(files = 1, additions = 5, deletions = 3, tests = 15, passed = 12),
            ),
        ),
        Task(
            id = "MF-2030",
            title = "退款状态机文档同步更新",
            summary = "根据退款模块实际实现，更新状态机文档中的 PARTIAL 状态与迁移约束，并补充旧接口兼容说明。",
            project = "Aurora 支付平台",
            repo = "lin/aurora-pay",
            status = TaskStatus.DELIVERED,
            priority = Priority.P2,
            risk = RiskLevel.LOW,
            source = SourceType.USER,
            sourceLabel = "用户手动创建",
            sourceDetail = "文档任务 · 由林深发起",
            createdAt = ago(2880),
            updatedAt = ago(1320),
            targetDevice = "Windows Worker",
            plan = listOf(
                PlanStep("p1", "对照代码梳理状态迁移", "从 RefundStatus 枚举提取", "done"),
                PlanStep("p2", "更新文档并校验链接", "新增 PARTIAL 状态与 3 条约束", "done"),
                PlanStep("p3", "用户审核", "审核通过，结果写入项目记忆", "done"),
            ),
            permissions = permissions(),
            timeline = listOf(
                timeline(2880, "林深", "创建文档任务", "仅修改 docs/refund-state-machine.md"),
                timeline(2760, "worker-win-01", "执行完成", "3 个文件变更，链接校验通过"),
                timeline(1440, "林深", "审核通过", "已交付并归档", "success"),
            ),
            memories = listOf(
                MemoryRef("M-024", "退款状态机文档位于 docs/refund-state-machine.md，新增状态需同步迁移表。", "MF-2030 任务产物", 0.9f),
            ),
            execution = Execution(
                workerId = "worker-win-01",
                workerName = "Windows Worker · 工作站",
                workspace = "D:\\worktrees\\aurora\\MF-2030",
                branch = "docs/refund-state-machine",
                startedAt = ago(2800),
                finishedAt = ago(2760),
                progress = 100,
                logs = listOf(
                    ExecutionLog(ago(2800), "cmd", "\$ git worktree add D:\\worktrees\\aurora\\MF-2030"),
                    ExecutionLog(ago(2790), "info", "解析 state_machine.py 并生成迁移表"),
                    ExecutionLog(ago(2760), "success", "✓ 文档已更新：新增 PARTIAL 状态与 3 条约束"),
                ),
                stats = ExecutionStats(files = 1, additions = 9, deletions = 0, tests = 0, passed = 0),
            ),
        ),
    )

    val events: List<EventItem> = listOf(
        EventItem(
            id = "EVT-774", source = SourceType.ANDROID, app = "财务告警机器人",
            title = "对账报表日期分组出现 8 小时偏移",
            summary = "对账日报连续三天出现日期错位，亚洲区交易被归入前一天。",
            receivedAt = ago(14), project = "Aurora 支付平台",
            tags = listOf("财务", "对账", "时区"),
            raw = "【财务告警】2026-12-09 对账日报：12-08 交易量较预期低 18.4%，疑似时区分组偏移。",
        ),
        EventItem(
            id = "EVT-772", source = SourceType.ANDROID, app = "钉钉客服群",
            title = "客户反馈结算页优惠券叠加未生效",
            summary = "客户上传截图：两券叠加后实付价仍按单张最大优惠计算。",
            receivedAt = ago(18), project = "Aurora 支付平台",
            status = EventStatus.PROCESSED, relatedTaskId = "MF-2042",
            tags = listOf("客服", "优惠券", "截图"),
            raw = "【钉钉客服群】客户反馈：结算页同时选择两张券，折后价没变。订单号 ORD-20260808-8821。",
        ),
        EventItem(
            id = "EVT-775", source = SourceType.FEISHU, app = "飞书 · 数据库课程项目群",
            title = "数据库课程项目下周中期检查",
            summary = "老师要求下周三前提交 ER 图、建表脚本和演示视频，组长 @ 了全员。",
            receivedAt = ago(22), project = "数据库课程项目",
            tags = listOf("课程", "截止日期", "飞书"),
            raw = "【飞书】下周三 18:00 前提交 ER 图、建表脚本、演示视频；下周四课堂抽查。",
        ),
        EventItem(
            id = "EVT-773", source = SourceType.GITHUB, app = "GitHub Issue #486",
            title = "coupon: stacked discount displays original price",
            summary = "两张优惠券同时使用时，结算页只计算单张最大优惠，折后价偏高。",
            receivedAt = ago(16), project = "Aurora 支付平台",
            status = EventStatus.MERGED, relatedTaskId = "MF-2042",
            dedupe = DedupeResult.DUPLICATE, matchedWith = "EVT-772",
            tags = listOf("优惠券", "结算", "GitHub"),
            raw = "When two coupons are applied, checkout summary uses max() instead of sum().",
        ),
        EventItem(
            id = "EVT-771", source = SourceType.DINGTALK, app = "产品-退款需求群",
            title = "退款需要支持按商品部分退款",
            summary = "产品经理确认口径：按商品明细退款，累计不超过可退金额，旧接口保持兼容。",
            receivedAt = ago(48), project = "Aurora 支付平台",
            status = EventStatus.PROCESSED, relatedTaskId = "MF-2041",
            dedupe = DedupeResult.SUPPLEMENT, matchedWith = "EVT-770",
            tags = listOf("退款", "需求变更", "P0"),
            raw = "@林深 部分退款这周必须上，财务已经确认口径：按商品明细退，累计不能超过可退金额。旧接口不能动。",
        ),
        EventItem(
            id = "EVT-770", source = SourceType.GITHUB, app = "GitHub Issue #482",
            title = "refund: support partial refund by items",
            summary = "需求 Issue：新增商品明细级退款，兼容旧版整单退款接口。",
            receivedAt = ago(55), project = "Aurora 支付平台",
            status = EventStatus.PROCESSED, relatedTaskId = "MF-2041",
            tags = listOf("退款", "Issue", "验收条件"),
            raw = "Acceptance criteria: refund by items; cumulative refund <= paid - refunded; legacy endpoint unchanged.",
        ),
        EventItem(
            id = "EVT-769", source = SourceType.ANDROID, app = "财务告警机器人",
            title = "退款回调重复导致重复入账",
            summary = "支付渠道重试退款回调，系统生成两条账务流水，金额 ¥299.00。",
            receivedAt = ago(182), project = "Aurora 支付平台",
            status = EventStatus.PROCESSED, relatedTaskId = "MF-2039",
            tags = listOf("支付", "回调", "幂等"),
            raw = "【财务告警】退款单 RF-20261209-0136 对应流水出现 2 条，渠道回调 event_id 重复。",
        ),
        EventItem(
            id = "EVT-765", source = SourceType.ANDROID, app = "日历",
            title = "周五 15:00 需求评审",
            summary = "日历提醒：周五下午需求评审会，与当前开发任务无关。",
            receivedAt = ago(30), status = EventStatus.IGNORED,
            tags = listOf("日程"),
            raw = "需求评审会 · 周五 15:00 · 会议室 3F-05",
        ),
    )

    val memories: List<MemoryItem> = listOf(
        MemoryItem("M-001", MemoryKind.DECISION, "退款金额校验以实付金额（paid_amount）为准，优惠券金额不计入可退金额。", "Aurora 支付平台", "GitHub PR #254 · 评审记录", ago(43200), 0.96f, related = listOf("MF-2041", "MF-1988")),
        MemoryItem("M-002", MemoryKind.DECISION, "退款回调以 event_id 作为幂等键，重复通知直接返回 200，不重复记账。", "Aurora 支付平台", "MF-2039 任务复盘", ago(70), 0.93f, related = listOf("MF-2039")),
        MemoryItem("M-003", MemoryKind.FACT, "Aurora 后端使用 Django 5.0 + DRF，测试框架 pytest，数据库 MySQL 8。", "Aurora 支付平台", "仓库配置", ago(86400), 0.99f),
        MemoryItem("M-004", MemoryKind.PREFERENCE, "用户倾向于小步提交，每个任务改动不超过 8 个文件，测试优先于手动验证。", "全局", "交互反馈归纳", ago(20160), 0.82f),
        MemoryItem("M-005", MemoryKind.ISSUE, "旧接口 POST /api/v1/refunds 默认整单退款，第三方调用方仍在使用，不能破坏兼容性。", "Aurora 支付平台", "代码注释 + 调用方统计", ago(10080), 0.9f, related = listOf("MF-2041")),
        MemoryItem("M-007", MemoryKind.DECISION, "可退金额口径历史上曾包含运费，2026-11 起调整为不含运费，旧记录需按版本区分。", "Aurora 支付平台", "需求变更记录 v2.2", ago(30000), 0.64f, MemoryStatus.CONFLICT, listOf("MF-2041")),
        MemoryItem("M-008", MemoryKind.FACT, "Android 通知采集仅限用户已授权的应用，金融类通知默认在端侧脱敏。", "全局", "隐私设置", ago(20000), 0.97f),
        MemoryItem("M-010", MemoryKind.DECISION, "高风险操作（push / deploy / migration）默认不授权，必须二次确认并记录审计日志。", "全局", "安全设计文档", ago(60000), 0.99f),
        MemoryItem("M-012", MemoryKind.DECISION, "同一订单最多叠加 2 张平台券，互斥券不可叠加，折扣金额不超过订单小计。", "Aurora 支付平台", "产品规则文档 v3.2", ago(8000), 0.76f, related = listOf("MF-2042")),
    )

    val devices: List<DeviceInfo> = listOf(
        DeviceInfo(
            "pixel-9", "Pixel 9 · 林深的手机", DeviceKind.ANDROID, DeviceStatus.ONLINE,
            "MindFlow 0.9.3 (debug)", "通知监听已授权 · 3 个应用 · 端侧脱敏已开启",
            listOf(
                DeviceMetric("电量", "76%", 76),
                DeviceMetric("本地缓存", "128 条事件", 32),
                DeviceMetric("网络", "Wi-Fi 6", 92),
            ),
            ago(0),
        ),
        DeviceInfo(
            "cloud-01", "个人智能中枢", DeviceKind.CLOUD, DeviceStatus.ONLINE,
            "Django 5.0 · Celery 5.4 · Redis 7",
            "事件融合 / 记忆检索 / 任务规划 / 调度",
            listOf(
                DeviceMetric("CPU", "34%", 34),
                DeviceMetric("内存", "58%", 58),
                DeviceMetric("任务队列", "2 个排队", 18),
            ),
            ago(0),
        ),
        DeviceInfo(
            "worker-win-01", "Windows Worker · 工作站", DeviceKind.WORKER, DeviceStatus.BUSY,
            "Windows 11 · Python 3.12 · Git 2.47",
            "当前执行 MF-2041 · 工作区已隔离",
            listOf(
                DeviceMetric("CPU", "46%", 46),
                DeviceMetric("内存", "52%", 52),
                DeviceMetric("磁盘", "71%", 71),
            ),
            ago(0),
        ),
    )

    val liveLogs: List<Pair<String, String>> = listOf(
        "info" to "→ 应用补丁 apps/refund/serializers.py",
        "cmd" to "\$ ruff check apps/refund apps/order",
        "success" to "All checks passed (0 errors)",
        "cmd" to "\$ python -m pytest tests/refund/test_partial_refund.py -q",
        "info" to "collected 26 items",
        "success" to "test_partial_refund_with_items PASSED",
        "success" to "test_cumulative_refund_exceeded PASSED",
        "success" to "test_legacy_full_refund_compatible PASSED",
        "info" to "… 21 more passed, 3 skipped",
        "info" to "正在收集执行证据并计算产物摘要…",
    )
}
