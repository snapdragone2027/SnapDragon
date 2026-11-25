package com.snapdragon.admin.security

import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import java.nio.ByteBuffer
import java.nio.charset.StandardCharsets
import java.security.KeyPairGenerator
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
    private const val DOMAIN = "SnapDragon-Admin-Device-Proof-v1\u0000"
    private val allowedPurposes = setOf("login", "refresh", "sensitive_action", "initial_enrollment")

    @Synchronized
    fun createKeyIfAbsent(): Unit {
        val keyStore = KeyStore.getInstance(KEYSTORE).apply { load(null) }
        if (keyStore.containsAlias(KEY_ALIAS)) return

        val generator = KeyPairGenerator.getInstance(
            KeyProperties.KEY_ALGORITHM_EC,
            KEYSTORE
        )
        val spec = KeyGenParameterSpec.Builder(
            KEY_ALIAS,
            KeyProperties.PURPOSE_SIGN
        )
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
        require(nonce.size == 32) { "Challenge nonce must be exactly 32 bytes" }
        require(purpose in allowedPurposes) { "Unsupported challenge purpose" }
        val uuid = UUID.fromString(challengeId)
        val purposeBytes = purpose.toByteArray(StandardCharsets.US_ASCII)
        require(purposeBytes.size <= 255)

        val message = ByteBuffer.allocate(
            DOMAIN.toByteArray(StandardCharsets.US_ASCII).size + 16 + 1 +
                purposeBytes.size + nonce.size
        ).apply {
            put(DOMAIN.toByteArray(StandardCharsets.US_ASCII))
            putLong(uuid.mostSignificantBits)
            putLong(uuid.leastSignificantBits)
            put(purposeBytes.size.toByte())
            put(purposeBytes)
            put(nonce)
        }.array()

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
