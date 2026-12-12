package com.snapdragon.customer.data

import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import java.nio.charset.StandardCharsets
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

class UrlVault {
    private val alias="snapdragon_url_v1"
    private val prefix="enc:v1:"
    fun encrypt(value:String):String {
        if(value.startsWith(prefix)) return value
        val cipher=Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.ENCRYPT_MODE,key())
        val encrypted=cipher.doFinal(value.toByteArray(StandardCharsets.UTF_8))
        return prefix+Base64.encodeToString(cipher.iv+encrypted,Base64.NO_WRAP)
    }
    fun decrypt(value:String):String {
        if(!value.startsWith(prefix)) return value
        val payload=Base64.decode(value.removePrefix(prefix),Base64.NO_WRAP)
        require(payload.size>12) { "Encrypted URL payload is invalid." }
        val iv=payload.copyOfRange(0,12)
        val ciphertext=payload.copyOfRange(12,payload.size)
        val cipher=Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.DECRYPT_MODE,key(),GCMParameterSpec(128,iv))
        return String(cipher.doFinal(ciphertext),StandardCharsets.UTF_8)
    }
    private fun key():SecretKey {
        val store=KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        (store.getKey(alias,null) as? SecretKey)?.let{return it}
        val generator=KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES,"AndroidKeyStore")
        generator.init(KeyGenParameterSpec.Builder(alias,KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
            .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
            .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
            .setRandomizedEncryptionRequired(true).setKeySize(256).build())
        return generator.generateKey()
    }
}
