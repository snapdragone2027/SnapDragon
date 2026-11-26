package com.snapdragon.admin.network

import com.snapdragon.admin.BuildConfig
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.io.BufferedReader
import java.io.InputStreamReader
import java.net.HttpURLConnection
import java.net.URL
import java.io.OutputStreamWriter
import java.time.Instant

/** Validates and revokes the same bearer session used by every platform API. */
class AdminSessionApi(private val baseUrl: String = BuildConfig.API_BASE_URL) {
    data class RotatedCredentials(
        val accessToken: String,
        val refreshToken: String,
        val sessionId: String,
        val accessExpiresAt: String,
        val refreshExpiresAt: String,
    )

    suspend fun refresh(refreshToken: String): RotatedCredentials = withContext(Dispatchers.IO) {
        require(refreshToken.isNotBlank())
        val response = request("/api/admin/refresh", "POST", refreshToken)
        val rotatedToken = response.getString("access_token")
        val expires = Instant.now().plusSeconds(response.optLong("expires_in_seconds", 43_200L)).toString()
        RotatedCredentials(
            accessToken = rotatedToken,
            refreshToken = response.optString("refresh_token", rotatedToken),
            sessionId = response.optString("session_id", "active"),
            accessExpiresAt = expires,
            refreshExpiresAt = expires,
        )
    }

    suspend fun logout(accessToken: String): Boolean = withContext(Dispatchers.IO) {
        require(accessToken.isNotBlank())
        request("/api/admin/logout", "POST", accessToken)
            .optString("status") == "ok"
    }

    private fun request(path: String, method: String, token: String): JSONObject {
        val origin = baseUrl.trim().trimEnd('/')
        require(origin.startsWith("https://", ignoreCase = true)) { "عنوان السيرفر الآمن غير مضبوط" }
        val parsed = URL(origin)
        require(parsed.userInfo == null && parsed.query == null && parsed.ref == null)
        val connection = (URL(origin + path).openConnection() as HttpURLConnection).apply {
            requestMethod = method
            connectTimeout = 10_000
            readTimeout = 15_000
            setRequestProperty("Accept", "application/json")
            setRequestProperty("X-SnapDragon-Client", "android")
            setRequestProperty("Authorization", "Bearer $token")
            if (method == "POST") {
                doOutput = true
                setRequestProperty("Content-Type", "application/json; charset=utf-8")
            }
            useCaches = false
        }
        try {
            if (method == "POST") OutputStreamWriter(connection.outputStream, Charsets.UTF_8).use { it.write("{}") }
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
