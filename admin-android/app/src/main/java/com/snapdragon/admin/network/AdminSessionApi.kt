package com.snapdragon.admin.network

import android.util.Base64
import com.snapdragon.admin.BuildConfig
import com.snapdragon.admin.security.DeviceKeyManager
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.io.BufferedReader
import java.io.InputStreamReader
import java.io.OutputStreamWriter
import java.net.HttpURLConnection
import java.net.URL

/** Device-bound refresh rotation and explicit server-side session revocation. */
class AdminSessionApi(private val baseUrl: String = BuildConfig.API_BASE_URL) {
    data class RotatedCredentials(
        val accessToken: String,
        val refreshToken: String,
        val sessionId: String,
        val accessExpiresAt: String,
        val refreshExpiresAt: String,
    )

    suspend fun refresh(refreshToken: String): RotatedCredentials = withContext(Dispatchers.IO) {
        require(refreshToken.startsWith("sd_rt_") && refreshToken.length in 60..128)
        val challenge = post("/admin/auth/refresh/challenge",
            JSONObject().put("refresh_token", refreshToken))
        val challengeId = challenge.getString("challenge_id")
        val nonceText = challenge.getString("nonce")
        val padded = nonceText + "=".repeat((4 - nonceText.length % 4) % 4)
        val nonce = Base64.decode(padded, Base64.URL_SAFE or Base64.NO_WRAP)
        val signature = DeviceKeyManager.signChallenge(challengeId, nonce, "refresh")
        val response = post("/admin/auth/refresh", JSONObject()
            .put("refresh_token", refreshToken)
            .put("challenge_id", challengeId)
            .put("challenge_nonce", nonceText)
            .put("device_signature", signature))
        RotatedCredentials(
            response.getString("access_token"),
            response.getString("refresh_token"),
            response.getString("session_id"),
            response.getString("access_expires_at"),
            response.getString("refresh_expires_at"),
        )
    }

    suspend fun logout(accessToken: String): Boolean = withContext(Dispatchers.IO) {
        require(accessToken.isNotBlank())
        post("/admin/auth/logout", JSONObject(),
            mapOf("Authorization" to "Bearer $accessToken")).optBoolean("revoked", false)
    }

    private fun post(path: String, body: JSONObject, headers: Map<String, String> = emptyMap()): JSONObject {
        val origin = baseUrl.trim().trimEnd('/')
        require(origin.startsWith("https://", ignoreCase = true)) { "Secure API address is not configured" }
        val parsed = URL(origin)
        require(parsed.userInfo == null && parsed.query == null && parsed.ref == null)
        require(path.startsWith("/") && !path.contains(".."))
        val connection = (URL(origin + path).openConnection() as HttpURLConnection).apply {
            requestMethod = "POST"
            connectTimeout = 10_000
            readTimeout = 15_000
            doOutput = true
            setRequestProperty("Accept", "application/json")
            setRequestProperty("Content-Type", "application/json; charset=utf-8")
            headers.forEach { (name, value) -> setRequestProperty(name, value) }
            useCaches = false
        }
        try {
            OutputStreamWriter(connection.outputStream, Charsets.UTF_8).use { it.write(body.toString()) }
            val status = connection.responseCode
            val stream = if (status in 200..299) connection.inputStream else connection.errorStream
            val responseText = stream?.let {
                BufferedReader(InputStreamReader(it, Charsets.UTF_8)).use { reader -> reader.readText() }
            }.orEmpty()
            if (status !in 200..299) throw AdminApiException(status)
            return JSONObject(responseText)
        } finally {
            connection.disconnect()
        }
    }
}
