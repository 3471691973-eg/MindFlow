package com.mindflow.app.data.dws

import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.channels.awaitClose
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.channelFlow
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.put
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.TimeZone

/**
 * Process-IPC bridge for a bundled DWS native binary.
 *
 * Protocol (one JSON object per line on stdin/stdout):
 *   {"op":"status"} / {"op":"conversations"} / {"op":"history","conversationId":"..."}
 *
 * The bridge is optional in this environment. If it is absent, the factory
 * falls back to [MockDwsGateway] and the UI shows the mock/unavailable state.
 * This class never claims a real DingTalk connection on its own.
 */
class NativeDwsGateway(
    private val bridgePath: String,
    private val configDir: String,
    private val keychainDir: String,
) : DwsGateway {

    override val isMock: Boolean = false
    private val json = Json { ignoreUnknownKeys = true }

    override suspend fun status(): DwsStatus = withContext(Dispatchers.IO) {
        if (!File(bridgePath).exists()) {
            return@withContext DwsStatus(
                connected = false,
                backend = "unavailable",
                isMock = false,
                message = "DWS native bridge 未打包到 nativeLibraryDir。",
            )
        }
        val response = runCatching {
            request(buildJsonObject { put("op", "status") })
        }.getOrElse {
            return@withContext DwsStatus(
                connected = false,
                backend = "error",
                isMock = false,
                message = it.message ?: "DWS bridge 调用失败",
            )
        }
        if (response == null) {
            DwsStatus(
                connected = false,
                backend = "error",
                isMock = false,
                message = "DWS bridge 未返回状态",
            )
        } else {
            val data = response["data"] as? JsonObject
            val error = response["error"] as? JsonObject
            if (response["ok"]?.toString()?.toBoolean() != true || data == null) {
                DwsStatus(
                    connected = false,
                    backend = "native-process",
                    isMock = false,
                    message = error?.get("message")?.toString()?.trim('"')
                        ?: "DWS bridge 未返回状态",
                )
            } else {
                DwsStatus(
                    connected = data["connected"]?.toString()?.toBoolean() ?: false,
                    account = DwsAccount(
                        displayName = data["displayName"]?.toString()?.trim('"').orEmpty(),
                        status = data["status"]?.toString()?.trim('"') ?: "unknown",
                    ),
                    backend = "native-process",
                    isMock = false,
                    version = data["version"]?.toString()?.trim('"').orEmpty(),
                    message = data["message"]?.toString()?.trim('"').orEmpty(),
                )
            }
        }
    }

    override suspend fun listConversations(): List<DwsConversation> = withContext(Dispatchers.IO) {
        val response = request(buildJsonObject { put("op", "conversations") }) ?: return@withContext emptyList()
        if (response["ok"]?.toString()?.toBoolean() != true) return@withContext emptyList()
        val data = response["data"] as? JsonObject ?: return@withContext emptyList()
        val result = data["result"] as? JsonObject
        val array = (
            data["conversations"]
                ?: result?.get("conversations")
                ?: data["items"]
                ?: result?.get("items")
                ?: data["result"]
            ) as? kotlinx.serialization.json.JsonArray ?: return@withContext emptyList()
        array.mapNotNull { element ->
            val item = element as? JsonObject ?: return@mapNotNull null
            val id = stringValue(item, "openConversationId", "conversationId", "id")
                ?: return@mapNotNull null
            val singleChat = item["singleChat"]?.toString()?.toBoolean() ?: false
            val groupType = stringValue(item, "groupType")
            DwsConversation(
                id = id,
                name = stringValue(item, "title", "name", "conversationTitle").orEmpty(),
                type = stringValue(item, "conversationType", "type")
                    ?: if (singleChat || groupType == "SINGLE_CHAT") "direct" else "group",
            )
        }
    }

    override suspend fun syncHistory(
        conversationId: String,
        cursor: String?,
        limit: Int,
    ): DwsHistoryPage = withContext(Dispatchers.IO) {
        val response = request(
            buildJsonObject {
                put("op", "history")
                put("conversationId", conversationId)
                put("cursor", cursor ?: "")
                put("limit", limit)
            }
        ) ?: return@withContext DwsHistoryPage(
            complete = false,
            stopReason = "bridge_unavailable",
            failures = listOf("DWS native bridge unavailable"),
        )
        if (response["ok"]?.toString()?.toBoolean() != true) {
            val error = response["error"] as? JsonObject
            return@withContext DwsHistoryPage(
                complete = false,
                stopReason = "bridge_error",
                failures = listOf(
                    error?.get("message")?.toString()?.trim('"') ?: "DWS history failed"
                ),
            )
        }
        val data = response["data"] as? JsonObject ?: return@withContext DwsHistoryPage(
            complete = false,
            stopReason = "bridge_empty_data",
            failures = listOf("DWS bridge returned no data"),
        )
        val result = data["result"] as? JsonObject
        val array = (
            data["messages"]
                ?: result?.get("messages")
                ?: data["items"]
                ?: result?.get("items")
                ?: data["result"]
            ) as? kotlinx.serialization.json.JsonArray ?: return@withContext DwsHistoryPage(
            complete = false,
            stopReason = "bridge_unknown_shape",
            failures = listOf("DWS bridge history shape is not supported"),
        )
        val messages = array.mapNotNull { element ->
            val item = element as? JsonObject ?: return@mapNotNull null
            val externalId = stringValue(item, "openMessageId", "messageId", "id")
                ?: return@mapNotNull null
            DwsMessage(
                externalId = externalId,
                conversationId = conversationId,
                conversationType = stringValue(item, "conversationType", "type") ?: "unknown",
                conversationName = stringValue(item, "conversationTitle", "title").orEmpty(),
                senderId = stringValue(item, "senderId", "senderUserId"),
                senderName = stringValue(item, "senderName", "sender"),
                messageType = stringValue(item, "msgType", "messageType", "contentType") ?: "text",
                content = stringValue(item, "text", "content").orEmpty(),
                contentStatus = "readable",
                sentAt = longValue(item, "sendTime", "timestamp")
                    ?: parseShanghaiTime(
                        stringValue(item, "createTime", "createAt", "sendTime")
                    )
                    ?: System.currentTimeMillis(),
                rawMetadata = item,
            )
        }
        val hasMore = data["hasMore"]?.toString()?.toBoolean() ?: false
        val stopReason = stringValue(data, "stopReason") ?: "bridge_history"
        val complete = if (stopReason == "single_page") {
            !hasMore
        } else {
            data["complete"]?.toString()?.toBoolean() ?: false
        }
        DwsHistoryPage(
            messages = messages,
            complete = complete,
            hasMore = hasMore,
            nextCursor = stringValue(data, "nextCursor")
                ?: (data["nextPage"] as? JsonObject)?.let {
                    stringValue(it, "time", "nextCursor")
                },
            stopReason = stopReason,
            failures = emptyList(),
        )
    }

    override fun subscribe(conversationIds: Set<String>): Flow<DwsMessage> = channelFlow {
        conversationIds.forEach { conversationId ->
            launch(Dispatchers.IO) {
                val process = ProcessBuilder(bridgePath, "--jsonl")
                    .redirectErrorStream(false)
                    .apply {
                        environment()["DWS_CONFIG_DIR"] = configDir
                        environment()["DWS_KEYCHAIN_DIR"] = keychainDir
                        environment()["HOME"] = configDir
                        environment()["TMPDIR"] = run {
                            val filesDir = File(configDir).parentFile?.parentFile
                            (filesDir?.let { File(it, "dws-tmp") }
                                ?: File(configDir, "tmp")).absolutePath
                        }
                    }
                    .start()
                val writer = process.outputStream.bufferedWriter()
                try {
                    val request = buildJsonObject {
                        put("id", java.util.UUID.randomUUID().toString())
                        put("op", "subscribe")
                        put("conversationId", conversationId)
                    }
                    writer.write(request.toString())
                    writer.newLine()
                    writer.flush()
                    val reader = process.inputStream.bufferedReader()
                    val ackLine = reader.readLine() ?: return@launch
                    val ack = runCatching {
                        json.decodeFromString(JsonObject.serializer(), ackLine)
                    }.getOrNull()
                    if (ack?.get("ok")?.toString()?.toBoolean() != true) {
                        val error = ack?.get("error") as? JsonObject
                        throw IllegalStateException(
                            error?.get("message")?.toString()?.trim('"')
                                ?: "DWS subscribe failed"
                        )
                    }
                    while (currentCoroutineContext().isActive) {
                        if (!reader.ready()) {
                            delay(100)
                            continue
                        }
                        val line = reader.readLine() ?: break
                        val element = runCatching {
                            json.parseToJsonElement(line) as? JsonObject
                        }.getOrNull() ?: continue
                        if (element["type"]?.toString()?.trim('"') == "error") {
                            throw IllegalStateException(
                                element["message"]?.toString()?.trim('"')
                                    ?: "DWS stream error"
                            )
                        }
                        toStreamMessage(element, conversationId)?.let { send(it) }
                    }
                } catch (exc: CancellationException) {
                    throw exc
                } catch (exc: Exception) {
                    throw IllegalStateException(exc.message ?: "DWS subscribe failed", exc)
                } finally {
                    runCatching { writer.close() }
                    // Let DWS consume observe stdin EOF and shut down cleanly.
                    val exited = runCatching {
                        process.waitFor(2, java.util.concurrent.TimeUnit.SECONDS)
                    }.getOrDefault(false)
                    if (!exited) {
                        runCatching { process.destroy() }
                    }
                }
            }
        }
        awaitClose { }
    }

    private fun toStreamMessage(element: JsonObject, requestedConversationId: String): DwsMessage? {
        val data = (element["data"] as? JsonObject) ?: element
        val externalId = stringValue(data, "openMessageId", "messageId", "id")
            ?: return null
        val senderObject = data["sender"] as? JsonObject
        val senderName = stringValue(data, "senderName", "sender")
            ?: senderObject?.let { stringValue(it, "name", "nick", "displayName") }
        return DwsMessage(
            externalId = externalId,
            conversationId = stringValue(data, "openConversationId", "conversationId")
                ?: requestedConversationId,
            conversationType = stringValue(data, "conversationType", "type") ?: "unknown",
            conversationName = stringValue(data, "conversationTitle", "title").orEmpty(),
            senderId = stringValue(data, "senderId", "senderUserId")
                ?: senderObject?.let { stringValue(it, "userId", "id") },
            senderName = senderName,
            messageType = stringValue(data, "msgType", "messageType", "contentType") ?: "text",
            content = stringValue(data, "text", "content").orEmpty(),
            contentStatus = "readable",
            sentAt = longValue(data, "sendTime", "timestamp")
                ?: parseShanghaiTime(
                    stringValue(data, "createTime", "createAt", "sendTime")
                )
                ?: System.currentTimeMillis(),
            rawMetadata = data,
        )
    }

    override suspend fun close() = Unit

    private fun stringValue(obj: JsonObject, vararg keys: String): String? =
        keys.firstNotNullOfOrNull { key ->
            (obj[key] as? JsonPrimitive)?.contentOrNull?.takeIf { it.isNotBlank() }
        }

    private fun longValue(obj: JsonObject, vararg keys: String): Long? =
        keys.firstNotNullOfOrNull { key ->
            (obj[key] as? JsonPrimitive)?.contentOrNull?.toLongOrNull()
        }

    private fun parseShanghaiTime(raw: String?): Long? {
        if (raw.isNullOrBlank()) return null
        val patterns = listOf("yyyy-MM-dd HH:mm:ss", "yyyy-MM-dd'T'HH:mm:ss'Z'")
        patterns.forEachIndexed { index, pattern ->
            val parsed = runCatching {
                SimpleDateFormat(pattern, Locale.US).apply {
                    timeZone = if (index == 0) {
                        TimeZone.getTimeZone("Asia/Shanghai")
                    } else {
                        TimeZone.getTimeZone("UTC")
                    }
                    isLenient = false
                }.parse(raw)?.time
            }.getOrNull()
            if (parsed != null) return parsed
        }
        return runCatching {
            SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ssXXX", Locale.US).parse(raw)?.time
        }.getOrNull()
    }

    private fun request(payload: JsonObject): JsonObject? {
        val requestId = java.util.UUID.randomUUID().toString()
        val body = buildJsonObject {
            payload.forEach { (key, value) -> put(key, value) }
            put("id", requestId)
        }
        val process = ProcessBuilder(bridgePath, "--jsonl")
            .redirectErrorStream(false)
            .apply {
                environment()["DWS_CONFIG_DIR"] = configDir
                environment()["DWS_KEYCHAIN_DIR"] = keychainDir
                environment()["HOME"] = configDir
            }
            .start()
        return try {
            process.outputStream.bufferedWriter().use { writer ->
                writer.write(body.toString())
                writer.newLine()
            }
            val line = process.inputStream.bufferedReader().readLine() ?: return null
            json.decodeFromString(JsonObject.serializer(), line)
        } finally {
            runCatching { process.destroy() }
        }
    }
}
