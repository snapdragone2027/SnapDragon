package com.snapdragon.admin.security

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import java.security.KeyPairGenerator
import java.security.MessageDigest
import java.security.KeyStore
import java.security.Signature
import java.security.spec.ECGenParameterSpec
import java.util.UUID

/**
 * P-256 device proof compatible with server/app/security/device_proof.py.
 *
 * The private key is generated and retained by Android Keystore. Only the
 * SubjectPublicKeyInfo public key and URL-safe signature may leave the device.
 */
object DeviceKeyManager {
    private const val KEYSTORE = "AndroidKeyStore"
    private const val KEY_ALIAS = "com.snapdragon.admin.device-proof.v1"
    private const val PEM_BEGIN = "-----BEGIN PUBLIC KEY-----"
    private const val PEM_END = "-----END PUBLIC KEY-----"
    private val allowedPurposes = setOf("login", "refresh", "sensitive_action", "initial_enrollment")

    fun deviceId(context: Context): String = deviceId(context, "default")

    fun deviceId(context: Context, accountEmail: String): String {
        val suffix = Base64.encodeToString(
            MessageDigest.getInstance("SHA-256").digest(accountEmail.trim().lowercase().toByteArray(Charsets.UTF_8)).copyOf(9),
            Base64.URL_SAFE or Base64.NO_WRAP or Base64.NO_PADDING,
        )
        val key = "device_id_$suffix"
        val preferences = context.applicationContext.getSharedPreferences("admin_device_identity", Context.MODE_PRIVATE)
        preferences.getString(key, null)?.let { return it }
        val created = UUID.randomUUID().toString()
        synchronized(this) {
            preferences.getString(key, null)?.let { return it }
            check(preferences.edit().putString(key, created).commit()) { "Unable to persist device identity" }
        }
        return created
    }

    @Synchronized
    fun createKeyIfAbsent(): Unit {
        val keyStore = KeyStore.getInstance(KEYSTORE).apply { load(null) }
        if (keyStore.containsAlias(KEY_ALIAS)) return

        val generator = KeyPairGenerator.getInstance(KeyProperties.KEY_ALGORITHM_EC, KEYSTORE)
        val spec = KeyGenParameterSpec.Builder(KEY_ALIAS, KeyProperties.PURPOSE_SIGN)
            .setAlgorithmParameterSpec(ECGenParameterSpec("secp256r1"))
            .setDigests(KeyProperties.DIGEST_SHA256)
            .setUserAuthenticationRequired(false)
            .build()
        generator.initialize(spec)
        generator.generateKeyPair()
    }

    /** Returns the public key as a PEM SubjectPublicKeyInfo block. */
    @Synchronized
    fun publicKeyPem(): String {
        createKeyIfAbsent()
        val keyStore = KeyStore.getInstance(KEYSTORE).apply { load(null) }
        val certificate = requireNotNull(keyStore.getCertificate(KEY_ALIAS)) {
            "Device public-key certificate is unavailable"
        }
        val encoded = Base64.encodeToString(certificate.publicKey.encoded, Base64.NO_WRAP)
        val wrapped = encoded.chunked(64).joinToString("\n")
        return "$PEM_BEGIN\n$wrapped\n$PEM_END\n"
    }

    /**
     * Signs the exact backend domain-separated message and returns unpadded
     * Base64URL. ECDSA/SHA-256 output is ASN.1 DER, as expected by cryptography.
     */
    @Synchronized
    fun signChallenge(challengeId: String, nonce: ByteArray, purpose: String): String {
        require(purpose in allowedPurposes) { "Unsupported challenge purpose" }
        val uuid = UUID.fromString(challengeId)
        val message = DeviceProofMessage.encode(uuid, nonce, purpose)

        createKeyIfAbsent()
        val keyStore = KeyStore.getInstance(KEYSTORE).apply { load(null) }
        val privateKey = requireNotNull(keyStore.getKey(KEY_ALIAS, null) as? java.security.PrivateKey) {
            "Device private key is unavailable"
        }
        val signer = Signature.getInstance("SHA256withECDSA")
        signer.initSign(privateKey)
        signer.update(message)
        return Base64.encodeToString(
            signer.sign(),
            Base64.URL_SAFE or Base64.NO_WRAP or Base64.NO_PADDING
        )
    }

    /** Removes the local key pair when the device is explicitly revoked/reset. */
    @Synchronized
    fun deleteKey() {
        val keyStore = KeyStore.getInstance(KEYSTORE).apply { load(null) }
        if (keyStore.containsAlias(KEY_ALIAS)) keyStore.deleteEntry(KEY_ALIAS)
    }
}
