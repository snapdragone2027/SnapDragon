package com.snapdragon.admin.network

import android.content.Context
import android.os.Build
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

/** Native administrator authentication using Android Keystore device proof and Cloudflare sessions. */
class AdminAuthApi(private val baseUrl: String = BuildConfig.API_BASE_URL) {
    data class Credentials(
        val accessToken: String,
        val refreshToken: String,
        val sessionId: String,
        val accessExpiresAt: String,
        val refreshExpiresAt: String,
        val email: String,
        val deviceId: String,
        val recoveryCodes: List<String> = emptyList(),
    )

    data class LoginPreparation(
        val email: String, val password: String, val legacyToken: String, val deviceId: String,
        val mfaEnabled: Boolean, val deviceRegistered: Boolean, val provisioningUri: String?, val provisioningSecret: String?,
    )

    data class RecoveryPreparation(
        val email: String, val deviceId: String, val challengeId: String, val nonce: String,
        val provisioningUri: String, val provisioningSecret: String,
    )

    suspend fun bootstrapOwner(email: String, password: String, bootstrapSecret: String) = withContext(Dispatchers.IO) {
        val normalizedEmail = email.trim().lowercase()
        require(normalizedEmail.contains("@")) { "اكتب بريدًا إلكترونيًا صحيحًا." }
        require(password.length >= 12) { "كلمة المرور يجب ألا تقل عن 12 حرفًا." }
        require(bootstrapSecret.length >= 32) { "رمز التهيئة يجب أن يكون 32 حرفًا على الأقل." }
        val invite = request(
            "/api/admin/bootstrap-invite",
            "POST",
            JSONObject().put("email", normalizedEmail),
            null,
            mapOf("X-SnapDragon-Bootstrap" to bootstrapSecret),
        )
        val token = invite.getString("invite_token")
        request(
            "/api/admin/enroll",
            "POST",
            JSONObject().put("email", normalizedEmail).put("invite_token", token).put("password", password),
            null,
        )
    }

    suspend fun resetOwnerPassword(email: String, newPassword: String, bootstrapSecret: String) = withContext(Dispatchers.IO) {
        val normalizedEmail = email.trim().lowercase()
        require(normalizedEmail.contains("@")) { "اكتب بريدًا إلكترونيًا صحيحًا." }
        require(newPassword.length >= 12) { "كلمة المرور يجب ألا تقل عن 12 حرفًا." }
        require(bootstrapSecret.length >= 32) { "رمز Cloudflare يجب أن يكون 32 حرفًا على الأقل." }
        request(
            "/api/admin/password-reset",
            "POST",
            JSONObject().put("email", normalizedEmail).put("new_password", newPassword),
            null,
            mapOf("X-SnapDragon-Bootstrap" to bootstrapSecret),
        )
    }

    suspend fun prepareLogin(context: Context, email: String, password: String): LoginPreparation = withContext(Dispatchers.IO) {
        require(email.isNotBlank()) { "اكتب البريد الإلكتروني" }
        require(password.isNotEmpty()) { "اكتب كلمة المرور" }
        val normalizedEmail = email.trim().lowercase()
        val identityPreferences = context.applicationContext.getSharedPreferences("admin_secure_session", Context.MODE_PRIVATE)
        val storedEmail = identityPreferences.getString("admin_email", null)
        val storedDeviceId = if (storedEmail.equals(normalizedEmail, ignoreCase = true)) identityPreferences.getString("admin_device_id", null) else null
        val deviceId = storedDeviceId ?: DeviceKeyManager.deviceId(context, normalizedEmail)
        val legacy = post("/api/admin/login", JSONObject().put("email", normalizedEmail).put("password", password))
        val legacyToken = legacy.optString("_legacy_token")
        require(legacyToken.isNotBlank()) { "تعذر إنشاء جلسة التهيئة الآمنة" }
        val status = get("/api/admin/security/status?device_id=$deviceId", legacyToken)
        val mfaEnabled = status.optBoolean("mfa_enabled", false)
        val registered = status.optBoolean("device_registered", false)
        val setup = if (mfaEnabled) null else post("/api/admin/security/mfa/setup", JSONObject(), legacyToken)
        val uri = setup?.getString("provisioning_uri")
        LoginPreparation(normalizedEmail, password, legacyToken, deviceId, mfaEnabled, registered, uri, setup?.optString("secret"))
    }

    suspend fun finishLogin(context: Context, pending: LoginPreparation, totpCode: String): Credentials = withContext(Dispatchers.IO) {
        require(totpCode.matches(Regex("^[0-9]{6}$"))) { "أدخل رمز المصادقة المكوّن من 6 أرقام" }
        val publicKey = DeviceKeyManager.publicKeyPem()
        val label = Build.MODEL?.take(120)?.ifBlank { "Android device" } ?: "Android device"
        if (!pending.mfaEnabled) {
            val enrollment = post(
                "/api/admin/security/mfa/verify",
                JSONObject().put("code", totpCode).put("label", label).put("algorithm", "P-256").put("public_key_pem", publicKey),
                pending.legacyToken,
            )
            val deviceId = enrollment.getString("device_id")
            val challenge = post("/api/admin/security/devices/challenge", JSONObject().put("device_id", deviceId), pending.legacyToken)
            val challengeId = challenge.getString("challenge_id")
            val nonce = challenge.getString("nonce")
            val signature = DeviceKeyManager.signChallenge(challengeId, decodeBase64Url(nonce), "initial_enrollment")
            val confirmed = post(
                "/api/admin/security/devices/confirm",
                JSONObject().put("device_id", deviceId).put("challenge_id", challengeId).put("nonce", nonce).put("signature", signature),
                pending.legacyToken,
            )
            return@withContext credentials(confirmed, pending.email, deviceId, jsonStringList(enrollment, "recovery_codes"))
        }
        if (!pending.deviceRegistered) {
            val enrollment = post(
                "/api/admin/security/devices",
                JSONObject().put("label", label).put("algorithm", "P-256").put("public_key_pem", publicKey).put("totp_code", totpCode),
                pending.legacyToken,
            )
            val deviceId = enrollment.getString("device_id")
            val challenge = post("/api/admin/security/devices/challenge", JSONObject().put("device_id", deviceId), pending.legacyToken)
            val challengeId = challenge.getString("challenge_id")
            val nonce = challenge.getString("nonce")
            val signature = DeviceKeyManager.signChallenge(challengeId, decodeBase64Url(nonce), "initial_enrollment")
            val confirmed = post(
                "/api/admin/security/devices/confirm",
                JSONObject().put("device_id", deviceId).put("challenge_id", challengeId).put("nonce", nonce).put("signature", signature),
                pending.legacyToken,
            )
            return@withContext credentials(confirmed, pending.email, deviceId)
        }
        val challenge = post(
            "/api/admin/device/challenge",
            JSONObject().put("email", pending.email).put("device_id", pending.deviceId).put("purpose", "login"),
        )
        val challengeId = challenge.getString("challenge_id")
        val nonce = challenge.getString("nonce")
        val signature = DeviceKeyManager.signChallenge(challengeId, decodeBase64Url(nonce), "login")
        val response = post(
            "/api/admin/device/login",
            JSONObject().put("email", pending.email).put("password", pending.password).put("totp_code", totpCode)
                .put("device_id", pending.deviceId).put("challenge_id", challengeId)
                .put("challenge_nonce", nonce).put("device_signature", signature),
        )
        credentials(response, pending.email, pending.deviceId)
    }

    suspend fun beginRecovery(email: String, password: String, recoveryCode: String, context: Context): RecoveryPreparation = withContext(Dispatchers.IO) {
        require(email.isNotBlank() && password.isNotEmpty() && recoveryCode.isNotBlank())
        val response = post(
            "/api/admin/device/recover",
            JSONObject().put("email", email.trim().lowercase()).put("password", password)
                .put("recovery_code", recoveryCode.trim()).put("device_label", Build.MODEL?.take(120) ?: "Android device")
                .put("algorithm", "P-256").put("public_key_pem", DeviceKeyManager.publicKeyPem()),
        )
        val uri = response.getString("provisioning_uri")
        val secret = android.net.Uri.parse(uri).getQueryParameter("secret") ?: throw IllegalStateException("Recovery TOTP secret is missing")
        RecoveryPreparation(email.trim().lowercase(), response.getString("device_id"), response.getString("challenge_id"), response.getString("nonce"), uri, secret)
    }

    suspend fun finishRecovery(pending: RecoveryPreparation, totpCode: String): Credentials = withContext(Dispatchers.IO) {
        require(totpCode.matches(Regex("^[0-9]{6}$"))) { "أدخل رمز المصادقة المكوّن من 6 أرقام" }
        val challenge = post("/api/admin/device/recover/challenge", JSONObject().put("email", pending.email).put("device_id", pending.deviceId))
        val challengeId = challenge.getString("challenge_id")
        val nonce = challenge.getString("nonce")
        val signature = DeviceKeyManager.signChallenge(challengeId, decodeBase64Url(nonce), "initial_enrollment")
        val response = post(
            "/api/admin/security/devices/confirm",
            JSONObject().put("device_id", pending.deviceId).put("challenge_id", challengeId)
                .put("nonce", nonce).put("signature", signature).put("totp_code", totpCode),
        )
        credentials(response, pending.email, pending.deviceId, jsonStringList(response, "recovery_codes"))
    }

    private fun credentials(response: JSONObject, email: String, deviceId: String, codes: List<String> = emptyList()): Credentials {
        val access = response.getString("access_token")
        val accessSeconds = response.optLong("access_expires_in", 300L)
        val refreshExpiry = response.optString("refresh_expires_at").ifBlank { Instant.now().plusSeconds(14 * 24 * 60 * 60L).toString() }
        return Credentials(access, response.getString("refresh_token"), response.getString("session_id"),
            Instant.now().plusSeconds(accessSeconds).toString(), refreshExpiry, email, deviceId, codes)
    }

    private fun jsonStringList(json: JSONObject, name: String): List<String> {
        val array = json.optJSONArray(name) ?: return emptyList()
        return (0 until array.length()).mapNotNull { array.optString(it).takeIf(String::isNotBlank) }
    }

    private fun post(path: String, body: JSONObject, bearer: String? = null): JSONObject = request(path, "POST", body, bearer)
    private fun get(path: String, bearer: String): JSONObject = request(path, "GET", null, bearer)

    private fun request(path: String, method: String, body: JSONObject?, bearer: String?, extraHeaders: Map<String, String> = emptyMap()): JSONObject {
        val origin = baseUrl.trim().trimEnd('/')
        require(origin.startsWith("https://", ignoreCase = true)) { "عنوان السيرفر الآمن غير مضبوط" }
        val parsed = URL(origin)
        require(parsed.userInfo == null && parsed.query == null && parsed.ref == null)
        require(path.startsWith("/") && !path.contains(".."))
        val connection = (URL(origin + path).openConnection() as HttpURLConnection).apply {
            requestMethod = method; connectTimeout = 10_000; readTimeout = 20_000
            setRequestProperty("Accept", "application/json")
            // Cloudflare only accepts bootstrap/login requests from the configured
            // SnapDragon Admin origin. This is a public origin value, not a secret.
            setRequestProperty("Origin", BuildConfig.ADMIN_DASHBOARD_ORIGIN)
            extraHeaders.forEach { (name, value) -> setRequestProperty(name, value) }
            if (body != null) { doOutput = true; setRequestProperty("Content-Type", "application/json; charset=utf-8") }
            if (!bearer.isNullOrBlank()) setRequestProperty("Authorization", "Bearer $bearer")
            useCaches = false
        }
        try {
            if (body != null) OutputStreamWriter(connection.outputStream, Charsets.UTF_8).use { it.write(body.toString()) }
            val status = connection.responseCode
            val stream = if (status in 200..299) connection.inputStream else connection.errorStream
            val text = stream?.let { BufferedReader(InputStreamReader(it, Charsets.UTF_8)).use { reader -> reader.readText() } }.orEmpty()
            if (status !in 200..299) throw AdminApiException(status, runCatching { JSONObject(text).optString("error").takeIf { it.isNotBlank() } }.getOrNull())
            val result = JSONObject(text)
            if (path == "/api/admin/login") {
                val cookie = connection.getHeaderField("Set-Cookie").orEmpty()
                val token = Regex("(?:^|;\\s*)sd_admin_session=([A-Za-z0-9_-]{40,64})").find(cookie)?.groupValues?.get(1)
                if (!token.isNullOrBlank()) result.put("_legacy_token", token)
            }
            return result
        } finally { connection.disconnect() }
    }

    private fun decodeBase64Url(value: String): ByteArray {
        val padded = value + "=".repeat((4 - value.length % 4) % 4)
        return Base64.decode(padded, Base64.URL_SAFE or Base64.NO_WRAP)
    }
}

class AdminApiException(val httpStatus: Int, val errorCode: String? = null) : Exception(
    when (errorCode) {
        "media_storage_not_configured" -> "تخزين الصور والفيديو غير مفعّل بعد. فعّل Cloudflare R2 وأنشئ مخزن snapdragon-admin-media."
        "unauthorized" -> "انتهت جلسة الأدمن أو أن الجهاز غير مسجل. سجّل الدخول مرة أخرى."
        "origin_not_allowed" -> "عنوان واجهة الإدارة غير متطابق مع إعداد السيرفر."
        "bootstrap_already_used" -> "حساب المالك موجود بالفعل. استخدم تسجيل الدخول بدل إنشاء حساب جديد."
        else -> "خدمة الإدارة رجعت HTTP $httpStatus" + (errorCode?.let { " ($it)" } ?: "")
    }
)