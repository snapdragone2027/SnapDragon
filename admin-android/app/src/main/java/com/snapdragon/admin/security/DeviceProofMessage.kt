package com.snapdragon.admin.security

import java.nio.ByteBuffer
import java.nio.charset.StandardCharsets
import java.util.UUID

/**
 * Pure, deterministic encoder for the backend's device-proof message.
 * Kept free of Android APIs so the wire format can be unit-tested on the JVM.
 */
internal object DeviceProofMessage {
    private const val DOMAIN = "SnapDragon-Admin-Device-Proof-v1\u0000"

    fun encode(challengeId: UUID, nonce: ByteArray, purpose: String): ByteArray {
        require(nonce.size == 32) { "Challenge nonce must be exactly 32 bytes" }
        val purposeBytes = purpose.toByteArray(StandardCharsets.US_ASCII)
        require(purposeBytes.size <= 255) { "Purpose is too long" }

        val domainBytes = DOMAIN.toByteArray(StandardCharsets.US_ASCII)
        return ByteBuffer.allocate(domainBytes.size + 16 + 1 + purposeBytes.size + nonce.size).apply {
            put(domainBytes)
            putLong(challengeId.mostSignificantBits)
            putLong(challengeId.leastSignificantBits)
            put(purposeBytes.size.toByte())
            put(purposeBytes)
            put(nonce)
        }.array()
    }
}
