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
import android.util.Base64

/**
 * HTTPS-only client for the server-issued, one-time administrator enrollment flow.
 * The TOTP provisioning URI is returned to the caller once and must never be logged.
 */
class AdminEnrollmentApi(
    private val baseUrl: String = BuildConfig.API_BASE_URL,
) {
    data class PendingEnrollment(
        val adminUserId: String,
        val deviceId: String,
        val provisioningUri: String,
        val challengeId: String,
        val challengeNonce: String,
    )

    suspend fun redeem(
        invitationToken: String,
        password: String,
        deviceLabel: String,
    ): PendingEnrollment = withContext(Dispatchers.IO) {
        require(invitationToken.length in 40..256) { "تحقق من رمز الدعوة." }
        require(password.length in 12..1024) { "كلمة المرور يجب ألا تقل عن 12 حرفًا." }
        require(deviceLabel.isNotBlank() && deviceLabel.length <= 120) { "اسم الجهاز غير صالح." }

        val response = post(
            "/admin/enrollment/redeem",
            JSONObject()
                .put("invitation_token", invitationToken)
                .put("password", password)
                .put("device_label", deviceLabel)
                .put("public_key_pem", DeviceKeyManager.publicKeyPem()),
        )
        PendingEnrollment(
            adminUserId = response.getString("admin_user_id"),
            deviceId = response.getString("device_id"),
            provisioningUri = response.getString("provisioning_uri"),
            challengeId = response.getString("challenge_id"),
            challengeNonce = response.getString("challenge_nonce"),
        )
    }

    suspend fun complete(pending: PendingEnrollment, totpCode: String): Boolean =
        withContext(Dispatchers.IO) {
            require(totpCode.matches(Regex("^[0-9]{6}$"))) { "أدخل رمز المصادقة المكوّن من 6 أرقام." }
            // The user may take time to configure an authenticator. Obtain a fresh
            // short-lived challenge immediately before signing so the proof does not
            // expire while the provisioning secret is being entered.
            val challenge = post(
                "/admin/enrollment/challenge",
                JSONObject()
                    .put("admin_user_id", pending.adminUserId)
                    .put("device_id", pending.deviceId),
            )
            val challengeId = challenge.getString("challenge_id")
            val challengeNonce = challenge.getString("challenge_nonce")
            val signature = DeviceKeyManager.signChallenge(
                challengeId,
                decodeBase64Url(challengeNonce),
                "initial_enrollment",
            )
            val response = post(
                "/admin/enrollment/complete",
                JSONObject()
                    .put("admin_user_id", pending.adminUserId)
                    .put("device_id", pending.deviceId)
                    .put("challenge_id", challengeId)
                    .put("challenge_nonce", challengeNonce)
                    .put("device_signature", signature)
                    .put("totp_code", totpCode),
            )
            response.optBoolean("activated", false)
        }

    private fun post(path: String, body: JSONObject): JSONObject {
        val origin = baseUrl.trim().trimEnd('/')
        require(origin.startsWith("https://", ignoreCase = true)) {
            "عنوان السيرفر الآمن غير مضبوط في نسخة التطبيق."
        }
        val parsed = URL(origin)
        require(parsed.userInfo == null && parsed.query == null && parsed.ref == null) {
            "عنوان السيرفر غير صالح."
        }
        require(path.startsWith("/") && !path.contains("..")) { "مسار الطلب غير صالح." }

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

    private fun decodeBase64Url(value: String): ByteArray {
        val padded = value + "=".repeat((4 - value.length % 4) % 4)
        return Base64.decode(padded, Base64.URL_SAFE or Base64.NO_WRAP)
    }
}
