package com.mindflow.app.util

import java.time.Duration
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter

private val clockFormatter = DateTimeFormatter
    .ofPattern("HH:mm:ss")
    .withZone(ZoneId.systemDefault())

private val dateTimeFormatter = DateTimeFormatter
    .ofPattern("MM-dd HH:mm")
    .withZone(ZoneId.systemDefault())

fun formatClock(iso: String): String =
    runCatching { clockFormatter.format(Instant.parse(iso)) }.getOrDefault("--:--")

fun formatDateTime(iso: String): String =
    runCatching { dateTimeFormatter.format(Instant.parse(iso)) }.getOrDefault(iso)

fun timeAgo(iso: String): String {
    val minutes = runCatching {
        Duration.between(Instant.parse(iso), Instant.now()).toMinutes()
    }.getOrDefault(0L)
    return when {
        minutes < 1 -> "刚刚"
        minutes < 60 -> "${minutes} 分钟前"
        minutes < 60 * 24 -> "${minutes / 60} 小时前"
        minutes < 60 * 24 * 7 -> "${minutes / 60 / 24} 天前"
        else -> formatDateTime(iso)
    }
}

fun percent(value: Float): String = "${(value * 100).toInt()}%"

fun inferSourceLabel(source: String): String = source
