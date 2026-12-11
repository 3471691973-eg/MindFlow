package com.mindflow.app.service

import android.app.Notification
import android.content.Context
import android.content.Intent
import android.provider.Settings
import android.service.notification.NotificationListenerService
import android.service.notification.StatusBarNotification
import androidx.core.app.NotificationManagerCompat
import com.mindflow.app.MindFlowApplication
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch

/**
 * 仅在用户主动授权、且应用处于采集白名单时读取通知。
 *
 * 安全约束：
 * - 不读取应用内部数据，只处理系统允许访问的通知；
 * - 金融、验证码、Token 等信息在端侧脱敏后才进入事件流；
 * - 同一通知 key + 内容只处理一次，避免重复创建事件；
 * - 用户可以随时在系统设置中撤销通知访问。
 */
class MindFlowNotificationListener : NotificationListenerService() {

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)

    override fun onNotificationPosted(sbn: StatusBarNotification) {
        val prefs = getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        if (!prefs.getBoolean(KEY_COLLECTION_ENABLED, true)) return
        if (sbn.packageName == applicationContext.packageName) return

        val authorized = prefs.getStringSet(KEY_PACKAGES, DEFAULT_PACKAGES)
            ?: DEFAULT_PACKAGES
        if (sbn.packageName !in authorized) return

        val extras = sbn.notification.extras ?: return
        val title = extras.getCharSequence(Notification.EXTRA_TITLE)?.toString().orEmpty()
        val text = buildString {
            extras.getCharSequence(Notification.EXTRA_TEXT)?.let { append(it) }
            extras.getCharSequence(Notification.EXTRA_BIG_TEXT)?.let {
                if (isNotEmpty()) append(" / ")
                append(it)
            }
        }
        if (title.isBlank() && text.isBlank()) return

        val fingerprint = "${sbn.key}:${(title + text).hashCode()}"
        if (prefs.getString(KEY_LAST_FINGERPRINT, null) == fingerprint) return
        prefs.edit()
            .putString(KEY_LAST_FINGERPRINT, fingerprint)
            .putLong(KEY_LAST_RECEIVED_AT, System.currentTimeMillis())
            .apply()

        val appName = runCatching {
            packageManager.getApplicationLabel(
                packageManager.getApplicationInfo(sbn.packageName, 0),
            ).toString()
        }.getOrDefault(sbn.packageName)

        val repository = (application as MindFlowApplication).repository
        scope.launch {
            repository.ingestNotification(
                appName = appName,
                title = redact(title).take(80),
                text = redact(text).take(300),
            )
        }
    }

    companion object {
        const val PREFS = "mindflow_notification_scope"
        const val KEY_COLLECTION_ENABLED = "collection_enabled"
        const val KEY_PACKAGES = "enabled_packages"
        const val KEY_LAST_RECEIVED_AT = "last_received_at"
        private const val KEY_LAST_FINGERPRINT = "last_fingerprint"

        val DEFAULT_PACKAGES: Set<String> = setOf(
            "com.alibaba.android.rimet", // 钉钉
            "com.github.android", // GitHub
        )

        fun isEnabled(context: Context): Boolean =
            NotificationManagerCompat.getEnabledListenerPackages(context)
                .contains(context.packageName)

        fun openSystemSettings(context: Context) {
            context.startActivity(
                Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
            )
        }

        fun authorizedPackages(context: Context): Set<String> =
            context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
                .getStringSet(KEY_PACKAGES, DEFAULT_PACKAGES)
                ?: DEFAULT_PACKAGES

        fun collectionEnabled(context: Context): Boolean =
            context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
                .getBoolean(KEY_COLLECTION_ENABLED, true)

        /** 端侧脱敏：敏感字段、长数字串与链接中的凭证不会上传 */
        fun redact(text: String): String {
            val sensitive = Regex(
                "(?i)(密码|验证码|口令|token|password|authorization|secret)[:：=\\s]*[^\\s,，;；]+",
            )
            return text
                .replace(sensitive) { match ->
                    "${match.groupValues[1]}=••••"
                }
                .replace(Regex("\\b\\d{8,}\\b"), "••••")
                .replace(Regex("(?i)(https?://\\S+)"), "[链接已隐藏]")
                .take(300)
        }
    }
}
