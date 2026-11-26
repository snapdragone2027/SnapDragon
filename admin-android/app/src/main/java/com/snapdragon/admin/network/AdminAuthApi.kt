package com.snapdragon.admin.network

import com.snapdragon.admin.BuildConfig
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.io.BufferedReader
import java.io.InputStreamReader
import java.io.OutputStreamWriter
import java.net.HttpURLConnection
import java.net.URL
import java.time.Instant

/** One Cloudflare-backed identity and bearer session for the whole SnapDragon platform. */
class AdminAuthApi(private val baseUrl: String = BuildConfig.API_BASE_URL) {
    data class Credentials(
        val accessToken: String,
        val refreshToken: String,
        val sessionId: String,
        val accessExpiresAt: String,
        val refreshExpiresAt: String,
    )

    suspend fun login(email: String, password: String): Credentials = withContext(Dispatchers.IO) {
        require(email.isNotBlank()) { "اكتب البريد الإلكتروني" }
        require(password.isNotEmpty()) { "اكتب كلمة المرور" }
        credentials(post("/api/admin/login", JSONObject()
            .put("email", email.trim())
            .put("password", password)))
    }

    suspend fun bootstrap(email: String, password: String, setupCode: String): Credentials =
        withContext(Dispatchers.IO) {
            require(email.isNotBlank()) { "اكتب البريد الإلكتروني" }
            require(password.length >= 12) { "كلمة المرور لازم تكون 12 حرفًا على الأقل" }
            require(setupCode.length >= 32) { "أدخل رمز التأسيس" }
            credentials(post(
                "/api/admin/bootstrap",
                JSONObject().put("email", email.trim()).put("password", password),
                mapOf("X-SnapDragon-Bootstrap" to setupCode.trim()),
            ))
        }


    suspend fun requestPasswordReset(email: String): Unit = withContext(Dispatchers.IO) {
        require(email.isNotBlank() && email.contains("@")) { "اكتب البريد الإلكتروني المسجل" }
        post("/api/admin/password-reset/request", JSONObject().put("email", email.trim()))
    }

    suspend fun confirmPasswordReset(email: String, code: String, newPassword: String): Unit =
        withContext(Dispatchers.IO) {
            require(code.matches(Regex("\\d{6}"))) { "رمز التحقق لازم يكون 6 أرقام" }
            require(newPassword.length >= 12) { "كلمة المرور الجديدة لازم تكون 12 حرفًا على الأقل" }
            post("/api/admin/password-reset/confirm", JSONObject()
                .put("email", email.trim())
                .put("code", code.trim())
                .put("new_password", newPassword))
        }

    private fun credentials(response: JSONObject): Credentials {
        val token = response.getString("access_token")
        val seconds = response.optLong("expires_in_seconds", 43_200L)
        val expires = Instant.now().plusSeconds(seconds).toString()
        return Credentials(
            accessToken = token,
            refreshToken = token,
            sessionId = response.optString("session_id", "active"),
            accessExpiresAt = expires,
            refreshExpiresAt = expires,
        )
    }

    private fun post(path: String, body: JSONObject, headers: Map<String, String> = emptyMap()): JSONObject {
        val origin = baseUrl.trim().trimEnd('/')
        require(origin.startsWith("https://", ignoreCase = true)) { "عنوان السيرفر الآمن غير مضبوط" }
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

class AdminApiException(val httpStatus: Int) :
    Exception("خدمة الإدارة رجعت HTTP $httpStatus")
