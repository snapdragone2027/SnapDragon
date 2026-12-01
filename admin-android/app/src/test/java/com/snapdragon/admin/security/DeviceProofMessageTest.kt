package com.snapdragon.admin.security

import java.util.UUID
import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Test

class DeviceProofMessageTest {
    @Test
    fun encodesBackendCanonicalMessageExactly() {
        val nonce = ByteArray(32) { it.toByte() }
        val encoded = DeviceProofMessage.encode(
            UUID.fromString("00112233-4455-6677-8899-aabbccddeeff"),
            nonce,
            "login"
        )
        val expectedHex = "536e6170447261676f6e2d41646d696e2d4465766963652d50726f6f662d763100" +
            "00112233445566778899aabbccddeeff" +
            "056c6f67696e" +
            "000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f"
        val actualHex = encoded.joinToString("") { "%02x".format(it.toInt() and 0xff) }
        assertEquals(expectedHex, actualHex)
    }

    @Test
    fun rejectsNonceWithWrongLength() {
        assertThrows(IllegalArgumentException::class.java) {
            DeviceProofMessage.encode(UUID.randomUUID(), ByteArray(31), "login")
        }
    }
}
