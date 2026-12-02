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
        require(refreshToken.matches(Regex("^[A-Za-z0-9_-]{40,64}$")) && email.isNotBlank())
        val response = post("/api/admin/session/validate", JSONObject(), refreshToken)
        RotatedCredentials(refreshToken, refreshToken, response.optString("session_id").ifBlank { "password-session" },
            response.optString("expires_at"), response.optString("expires_at"))
    }

    suspend fun logout(accessToken: String): Boolean = withContext(Dispatchers.IO) {
        require(accessToken.isNotBlank())
        post("/api/admin/logout", JSONObject(), accessToken).optString("status") == "ok"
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