package com.snapdragon.admin.security

import android.util.Base64
import java.security.KeyFactory
import java.security.Signature
import java.security.spec.X509EncodedKeySpec
import java.util.UUID
import org.junit.Assert.assertTrue
import org.junit.Test

class DeviceKeyManagerInstrumentedTest {
    @Test
    fun keystoreSignatureVerifiesWithExportedPublicKey() {
        DeviceKeyManager.deleteKey()
        try {
            val pem = DeviceKeyManager.publicKeyPem()
            val encodedKey = pem
                .replace("-----BEGIN PUBLIC KEY-----", "")
                .replace("-----END PUBLIC KEY-----", "")
                .replace("\n", "")
                .trim()
            val publicKeyBytes = Base64.decode(encodedKey, Base64.DEFAULT)
            val publicKey = KeyFactory.getInstance("EC")
                .generatePublic(X509EncodedKeySpec(publicKeyBytes))

            val challengeId = UUID.fromString("00112233-4455-6677-8899-aabbccddeeff")
            val nonce = ByteArray(32) { it.toByte() }
            val signatureText = DeviceKeyManager.signChallenge(
                challengeId.toString(),
                nonce,
                "initial_enrollment"
            )
            val signatureBytes = Base64.decode(
                signatureText,
                Base64.URL_SAFE or Base64.NO_WRAP or Base64.NO_PADDING
            )
            val verifier = Signature.getInstance("SHA256withECDSA")
            verifier.initVerify(publicKey)
            verifier.update(DeviceProofMessage.encode(challengeId, nonce, "initial_enrollment"))

            assertTrue("Android Keystore signature must verify against its public key", verifier.verify(signatureBytes))
        } finally {
            DeviceKeyManager.deleteKey()
        }
    }
}
