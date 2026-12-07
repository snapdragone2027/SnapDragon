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
import java.time.Instant

/** Device-proof refresh rotation and immediate server-side session revocation. */
class AdminSessionApi(private val baseUrl: String = BuildConfig.API_BASE_URL) {
    data class RotatedCredentials(
        val accessToken: String, val refreshToken: String, val sessionId: String,
        val accessExpiresAt: String, val refreshExpiresAt: String,
    )

    suspend fun refresh(refreshToken: String, email: String, deviceId: String): RotatedCredentials = withContext(Dispatchers.IO) {
        require(refreshToken.startsWith("sd_rt_") && refreshToken.length in 60..128 && email.isNotBlank() && deviceId.isNotBlank())
        val challenge = post("/api/admin/device/challenge",
            JSONObject().put("email", email.trim().lowercase()).put("device_id", deviceId).put("purpose", "refresh"))
        val challengeId = challenge.getString("challenge_id")
        val nonce = challenge.getString("nonce")
        val signature = DeviceKeyManager.signChallenge(challengeId, decodeBase64Url(nonce), "refresh")
        val response = post("/api/admin/device/refresh",
            JSONObject().put("refresh_token", refreshToken).put("challenge_id", challengeId)
                .put("challenge_nonce", nonce).put("device_signature", signature))
        RotatedCredentials(
            response.getString("access_token"), response.getString("refresh_token"), response.getString("session_id"),
            Instant.now().plusSeconds(response.optLong("access_expires_in", 300L)).toString(),
            response.optString("refresh_expires_at")
        )
    }

    suspend fun logout(accessToken: String): Boolean = withContext(Dispatchers.IO) {
        require(accessToken.startsWith("sd_at_") && accessToken.isNotBlank())
        post("/api/admin/device/logout", JSONObject(), accessToken).optString("status") == "ok"
    }

    private fun post(path: String, body: JSONObject, bearer: String? = null): JSONObject {
        val origin = baseUrl.trim().trimEnd('/')
        require(origin.startsWith("https://", ignoreCase = true)) { "عنوان السيرفر الآمن غير مضبوط" }
        val parsed = URL(origin)
        require(parsed.userInfo == null && parsed.query == null && parsed.ref == null)
        require(path.startsWith("/") && !path.contains(".."))
        val connection = (URL(origin + path).openConnection() as HttpURLConnection).apply {
            requestMethod = "POST"; connectTimeout = 10_000; readTimeout = 20_000; doOutput = true
            setRequestProperty("Accept", "application/json")
            setRequestProperty("Content-Type", "application/json; charset=utf-8")
            setRequestProperty("Origin", BuildConfig.ADMIN_DASHBOARD_ORIGIN)
            if (!bearer.isNullOrBlank()) setRequestProperty("Authorization", "Bearer $bearer")
            useCaches = false
        }
        try {
            OutputStreamWriter(connection.outputStream, Charsets.UTF_8).use { it.write(body.toString()) }
            val status = connection.responseCode
            val stream = if (status in 200..299) connection.inputStream else connection.errorStream
            val text = stream?.let { BufferedReader(InputStreamReader(it, Charsets.UTF_8)).use { reader -> reader.readText() } }.orEmpty()
            if (status !in 200..299) throw AdminApiException(status, runCatching { JSONObject(text).optString("error").takeIf { it.isNotBlank() } }.getOrNull())
            return JSONObject(text)
        } finally { connection.disconnect() }
    }

    private fun decodeBase64Url(value: String): ByteArray {
        val padded = value + "=".repeat((4 - value.length % 4) % 4)
        return Base64.decode(padded, Base64.URL_SAFE or Base64.NO_WRAP)
    }
}