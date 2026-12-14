package com.mindflow.app.service

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.IBinder
import androidx.core.app.NotificationCompat
import androidx.core.app.ServiceCompat
import com.mindflow.app.MainActivity
import com.mindflow.app.MindFlowApplication
import com.mindflow.app.R
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.launch

/**
 * Keeps the realtime DWS subscription alive while the app is backgrounded.
 *
 * The service only starts the repository subscription; it does not fake a
 * successful Stream. If DWS is not authenticated the repository state exposes
 * the real error and the notification reflects it.
 */
class DwsStreamForegroundService : Service() {

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    private lateinit var repository: com.mindflow.app.data.repository.DwsSyncRepository

    override fun onCreate() {
        super.onCreate()
        repository = (application as MindFlowApplication).dwsRepository
        createChannel()
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        when (intent?.action) {
            ACTION_STOP -> {
                repository.stopRealtime()
                stopForeground(STOP_FOREGROUND_REMOVE)
                stopSelf()
                return START_NOT_STICKY
            }
            else -> {
                startForegroundCompat(buildNotification("正在连接钉钉消息…"))
                scope.launch {
                    repository.startRealtime()
                    if (!repository.state.value.realtimeActive) {
                        // No enabled conversation or no credentials: do not leave
                        // a stale foreground notification claiming to listen.
                        stopForeground(STOP_FOREGROUND_REMOVE)
                        stopSelf()
                    }
                }
                scope.launch {
                    repository.state.collectLatest { state ->
                        val text = when {
                            state.lastError != null -> "采集异常：${state.lastError}"
                            state.realtimeActive -> "正在监听钉钉消息"
                            state.status.connected -> "已连接，等待实时事件"
                            else -> "钉钉未登录，实时监听不可用"
                        }
                        updateNotification(text)
                    }
                }
            }
        }
        return START_STICKY
    }

    override fun onDestroy() {
        repository.stopRealtime()
        scope.cancel()
        super.onDestroy()
    }

    override fun onBind(intent: Intent?): IBinder? = null

    private fun startForegroundCompat(notification: Notification) {
        val type = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC
        } else {
            0
        }
        ServiceCompat.startForeground(this, NOTIFICATION_ID, notification, type)
    }

    private fun updateNotification(text: String) {
        val manager = getSystemService(NotificationManager::class.java)
        manager.notify(NOTIFICATION_ID, buildNotification(text))
    }

    private fun buildNotification(text: String): Notification {
        val openIntent = PendingIntent.getActivity(
            this,
            0,
            Intent(this, MainActivity::class.java),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
        val stopIntent = PendingIntent.getService(
            this,
            1,
            Intent(this, DwsStreamForegroundService::class.java).setAction(ACTION_STOP),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
        return NotificationCompat.Builder(this, CHANNEL_ID)
            .setSmallIcon(R.mipmap.ic_launcher)
            .setContentTitle("MindFlow 钉钉采集")
            .setContentText(text)
            .setContentIntent(openIntent)
            .setOngoing(true)
            .addAction(0, "停止监听", stopIntent)
            .setPriority(NotificationCompat.PRIORITY_LOW)
            .build()
    }

    private fun createChannel() {
        val manager = getSystemService(NotificationManager::class.java)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            manager.createNotificationChannel(
                NotificationChannel(
                    CHANNEL_ID,
                    "钉钉实时采集",
                    NotificationManager.IMPORTANCE_LOW,
                )
            )
        }
    }

    companion object {
        const val ACTION_START = "com.mindflow.app.action.DWS_STREAM_START"
        const val ACTION_STOP = "com.mindflow.app.action.DWS_STREAM_STOP"
        private const val CHANNEL_ID = "dws_stream"
        private const val NOTIFICATION_ID = 4102
    }
}
