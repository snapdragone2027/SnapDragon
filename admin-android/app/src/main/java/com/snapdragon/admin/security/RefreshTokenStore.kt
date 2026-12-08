package com.snapdragon.admin.security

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
 * Persists only the refresh token, encrypted with an AES-256-GCM key that
 * never leaves Android Keystore. Access tokens remain memory-only.
 */
class RefreshTokenStore(context: Context) {
    private val preferences = context.applicationContext
        .getSharedPreferences("admin_secure_session", Context.MODE_PRIVATE)

    @Synchronized
    fun save(token: String) {
        save(token, preferences.getString(KEY_EMAIL, null).orEmpty(), preferences.getString(KEY_DEVICE_ID, null).orEmpty())
    }

    @Synchronized
    fun save(token: String, email: String, deviceId: String) {
        require(isSupportedRefreshToken(token)) {
            "Invalid refresh credential"
        }
        val cipher = Cipher.getInstance(TRANSFORMATION)
        cipher.init(Cipher.ENCRYPT_MODE, getOrCreateKey())
        val encrypted = cipher.doFinal(token.toByteArray(Charsets.UTF_8))
        val encodedIv = Base64.encodeToString(cipher.iv, Base64.NO_WRAP)
        val encodedCiphertext = Base64.encodeToString(encrypted, Base64.NO_WRAP)
        check(preferences.edit()
            .putString(KEY_IV, encodedIv)
            .putString(KEY_CIPHERTEXT, encodedCiphertext)
            .putString(KEY_EMAIL, email)
            .putString(KEY_DEVICE_ID, deviceId)
            .commit()) { "Unable to persist protected session" }
    }

    @Synchronized
    fun read(): String? {
        val ivText = preferences.getString(KEY_IV, null) ?: return null
        val ciphertextText = preferences.getString(KEY_CIPHERTEXT, null) ?: return null
        return try {
            val cipher = Cipher.getInstance(TRANSFORMATION)
            cipher.init(
                Cipher.DECRYPT_MODE,
                getOrCreateKey(),
                GCMParameterSpec(128, Base64.decode(ivText, Base64.NO_WRAP)),
            )
            val plaintext = cipher.doFinal(Base64.decode(ciphertextText, Base64.NO_WRAP))
            String(plaintext, Charsets.UTF_8).takeIf(::isSupportedRefreshToken)
        } catch (_: Exception) {
            clear()
            null
        }
    }

    fun readEmail(): String? = preferences.getString(KEY_EMAIL, null)

    fun readDeviceId(): String? = preferences.getString(KEY_DEVICE_ID, null)

    @Synchronized
    fun clear() {
        preferences.edit().remove(KEY_IV).remove(KEY_CIPHERTEXT).commit()
    }

    private fun isSupportedRefreshToken(token: String): Boolean =
        token.matches(Regex("^[A-Za-z0-9_-]{40,64}$")) ||
            token.matches(Regex("^sd_rt_[A-Za-z0-9_-]{64}$"))

    private fun getOrCreateKey(): SecretKey {
        val keyStore = KeyStore.getInstance(KEYSTORE).apply { load(null) }
        (keyStore.getKey(KEY_ALIAS, null) as? SecretKey)?.let { return it }

        val generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, KEYSTORE)
        generator.init(
            KeyGenParameterSpec.Builder(
                KEY_ALIAS,
                KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT,
            )
                .setKeySize(256)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setRandomizedEncryptionRequired(true)
                .build(),
        )
        return generator.generateKey()
    }

    private companion object {
        const val KEYSTORE = "AndroidKeyStore"
        const val KEY_ALIAS = "com.snapdragon.admin.refresh-token.v1"
        const val TRANSFORMATION = "AES/GCM/NoPadding"
        const val KEY_IV = "refresh_iv"
        const val KEY_CIPHERTEXT = "refresh_ciphertext"
        const val KEY_EMAIL = "admin_email"
        const val KEY_DEVICE_ID = "admin_device_id"
    }
}
