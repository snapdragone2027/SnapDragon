package com.snapdragon.client

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

class ClientVault(context:Context) {
    private val prefs=context.getSharedPreferences("snapdragon_client_secure",Context.MODE_PRIVATE)
    private val alias="snapdragon_client_v1"
    private fun key():SecretKey {
        val store=KeyStore.getInstance("AndroidKeyStore").apply{load(null)}
        (store.getKey(alias,null) as? SecretKey)?.let{return it}
        val generator=KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES,"AndroidKeyStore")
        generator.init(KeyGenParameterSpec.Builder(alias,KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
            .setBlockModes(KeyProperties.BLOCK_MODE_GCM).setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
            .setRandomizedEncryptionRequired(true).build())
        return generator.generateKey()
    }
    fun put(name:String,value:String) {
        val cipher=Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.ENCRYPT_MODE,key())
        val encrypted=cipher.iv+cipher.doFinal(value.toByteArray(Charsets.UTF_8))
        prefs.edit().putString(name,Base64.encodeToString(encrypted,Base64.NO_WRAP)).apply()
    }
    fun get(name:String):String? {
        val encoded=prefs.getString(name,null)?:return null
        return try {
            val bytes=Base64.decode(encoded,Base64.NO_WRAP)
            if(bytes.size<13)return null
            val cipher=Cipher.getInstance("AES/GCM/NoPadding")
            cipher.init(Cipher.DECRYPT_MODE,key(),GCMParameterSpec(128,bytes.copyOfRange(0,12)))
            String(cipher.doFinal(bytes.copyOfRange(12,bytes.size)),Charsets.UTF_8)
        } catch(_:Exception) { prefs.edit().remove(name).apply();null }
    }
    fun deviceKey():String=get("device_key")?:java.util.UUID.randomUUID().toString().also{put("device_key",it)}
    fun clearSession(){prefs.edit().remove("session_token").remove("session_name").remove("session_email").apply()}
}
