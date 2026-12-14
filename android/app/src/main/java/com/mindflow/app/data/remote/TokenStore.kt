package com.mindflow.app.data.remote

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

/**
 * Token 与当前会话信息的本机存储。
 *
 * access / refresh 使用 Android Keystore 中的 AES/GCM 密钥加密后再写入
 * SharedPreferences，不引入额外第三方依赖；Keystore 不可用时降级为不保存，
 * 但不会把明文写盘。
 */
class TokenStore(context: Context) {

    private val prefs = context.applicationContext
        .getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)

    @Synchronized
    fun saveTokens(access: String, refresh: String?) {
        val editor = prefs.edit()
        encrypt(access)?.let { editor.putString(KEY_ACCESS, it) } ?: editor.remove(KEY_ACCESS)
        refresh?.let { encrypt(it) }?.let { editor.putString(KEY_REFRESH, it) }
            ?: editor.remove(KEY_REFRESH)
        editor.apply()
    }

    @Synchronized
    fun accessToken(): String? = readEncrypted(KEY_ACCESS)

    @Synchronized
    fun refreshToken(): String? = readEncrypted(KEY_REFRESH)

    @Synchronized
    fun clearTokens() {
        prefs.edit()
            .remove(KEY_ACCESS)
            .remove(KEY_REFRESH)
            .remove(KEY_CONVERSATION)
            .apply()
    }

    fun saveConversationId(conversationId: Long?) {
        prefs.edit()
            .apply {
                if (conversationId == null) remove(KEY_CONVERSATION)
                else putLong(KEY_CONVERSATION, conversationId)
            }
            .apply()
    }

    fun conversationId(): Long? =
        if (prefs.contains(KEY_CONVERSATION)) prefs.getLong(KEY_CONVERSATION, 0L)
        else null

    private fun readEncrypted(key: String): String? {
        val payload = prefs.getString(key, null) ?: return null
        return decrypt(payload)
    }

    private fun encrypt(value: String): String? = runCatching {
        val cipher = Cipher.getInstance(TRANSFORMATION)
        cipher.init(Cipher.ENCRYPT_MODE, secretKey())
        val iv = Base64.encodeToString(cipher.iv, Base64.NO_WRAP)
        val cipherText = Base64.encodeToString(cipher.doFinal(value.toByteArray()), Base64.NO_WRAP)
        "$iv:$cipherText"
    }.getOrNull()

    private fun decrypt(payload: String): String? = runCatching {
        val (iv, cipherText) = payload.split(":", limit = 2)
        val cipher = Cipher.getInstance(TRANSFORMATION)
        cipher.init(
            Cipher.DECRYPT_MODE,
            secretKey(),
            GCMParameterSpec(GCM_TAG_LENGTH, Base64.decode(iv, Base64.NO_WRAP)),
        )
        String(cipher.doFinal(Base64.decode(cipherText, Base64.NO_WRAP)))
    }.getOrNull()

    private fun secretKey(): SecretKey {
        val keyStore = KeyStore.getInstance(ANDROID_KEYSTORE).apply { load(null) }
        (keyStore.getEntry(KEY_ALIAS, null) as? KeyStore.SecretKeyEntry)
            ?.let { return it.secretKey }

        val generator = KeyGenerator.getInstance(
            KeyProperties.KEY_ALGORITHM_AES,
            ANDROID_KEYSTORE,
        )
        generator.init(
            KeyGenParameterSpec.Builder(
                KEY_ALIAS,
                KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT,
            )
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .build(),
        )
        return generator.generateKey()
    }

    companion object {
        private const val PREFS_NAME = "mindflow_session"
        private const val KEY_ACCESS = "access_token"
        private const val KEY_REFRESH = "refresh_token"
        private const val KEY_CONVERSATION = "conversation_id"
        private const val KEY_ALIAS = "mindflow_token_key"
        private const val ANDROID_KEYSTORE = "AndroidKeyStore"
        private const val TRANSFORMATION = "AES/GCM/NoPadding"
        private const val GCM_TAG_LENGTH = 128
    }
}
