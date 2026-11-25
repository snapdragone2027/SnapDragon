package com.snapdragon.admin.network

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
import java.util.UUID

/**
 * Minimal HTTPS-only client for the implemented administrator login contract.
 * The API origin is supplied at build time; an unset or non-HTTPS origin fails closed.
 * Credentials are never logged or persisted by this class.
 */
class AdminAuthApi(
    private val baseUrl: String = BuildConfig.API_BASE_URL,
) {
    data class Credentials(
        val accessToken: String,
        val refreshToken: String,
        val sessionId: String,
        val accessExpiresAt: String,
        val refreshExpiresAt: String,
    )

    suspend fun login(
        email: String,
        password: String,
        totpCode: String,
        deviceId: UUID,
    ): Credentials = withContext(Dispatchers.IO) {
        require(email.isNotBlank()) { "Email is required" }
        require(password.isNotEmpty()) { "Password is required" }
        require(totpCode.matches(Regex("^[0-9]{6}$"))) { "A six-digit authenticator code is required" }

        val challenge = post(
            "/admin/auth/challenge",
            JSONObject()
                .put("email", email.trim())
                .put("device_id", deviceId.toString()),
        )
        val challengeId = challenge.getString("challenge_id")
        val nonce = decodeBase64Url(challenge.getString("nonce"))
        val signature = DeviceKeyManager.signChallenge(challengeId, nonce, "login")

        val response = post(
            "/admin/auth/login",
            JSONObject()
                .put("email", email.trim())
                .put("password", password)
                .put("totp_code", totpCode)
                .put("device_id", deviceId.toString())
                .put("challenge_id", challengeId)
                .put("challenge_nonce", challenge.getString("nonce"))
                .put("device_signature", signature),
        )
        Credentials(
            accessToken = response.getString("access_token"),
            refreshToken = response.getString("refresh_token"),
            sessionId = response.getString("session_id"),
            accessExpiresAt = response.getString("access_expires_at"),
            refreshExpiresAt = response.getString("refresh_expires_at"),
        )
    }

    private fun post(path: String, body: JSONObject): JSONObject {
        val origin = baseUrl.trim().trimEnd('/')
        require(origin.startsWith("https://", ignoreCase = true)) {
            "Secure API address is not configured"
        }
        val parsed = URL(origin)
        require(parsed.userInfo == null && parsed.query == null && parsed.ref == null) {
            "Invalid API address"
        }
        require(path.startsWith("/") && !path.contains("..")) { "Invalid API path" }

        val connection = (URL(origin + path).openConnection() as HttpURLConnection).apply {
            requestMethod = "POST"
            connectTimeout = 10_000
            readTimeout = 15_000
            doOutput = true
            setRequestProperty("Accept", "application/json")
            setRequestProperty("Content-Type", "application/json; charset=utf-8")
            useCaches = false
        }
        try {
            OutputStreamWriter(connection.outputStream, Charsets.UTF_8).use { writer ->
                writer.write(body.toString())
            }
            val status = connection.responseCode
            val stream = if (status in 200..299) connection.inputStream else connection.errorStream
            val responseText = stream?.let { input ->
                BufferedReader(InputStreamReader(input, Charsets.UTF_8)).use { it.readText() }
            }.orEmpty()
            if (status !in 200..299) {
                // Do not expose server response bodies: they may contain operational detail.
                throw AdminApiException(status)
            }
            return JSONObject(responseText)
        } finally {
            connection.disconnect()
        }
    }

    private fun decodeBase64Url(value: String): ByteArray {
        val padded = value + "=".repeat((4 - value.length % 4) % 4)
        return android.util.Base64.decode(
            padded,
            android.util.Base64.URL_SAFE or android.util.Base64.NO_WRAP,
        )
    }
}

class AdminApiException(val httpStatus: Int) :
    Exception("Administrator service request failed (HTTP $httpStatus)")
