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
        val email: String, val password: String, val pin: String, val legacyToken: String, val deviceId: String,
        val mfaEnabled: Boolean, val deviceRegistered: Boolean, val provisioningUri: String?, val provisioningSecret: String?,
        val challengeId: String? = null, val nonce: String? = null,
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

    suspend fun enrollInvitedAdmin(email: String, password: String, pin: String, inviteToken: String) = withContext(Dispatchers.IO) {
        val normalizedEmail = email.trim().lowercase()
        require(normalizedEmail.contains("@")) { "اكتب بريدًا إلكترونيًا صحيحًا." }
        require(password.length >= 12) { "كلمة المرور يجب ألا تقل عن 12 حرفًا." }
        require(pin.matches(Regex("^[0-9]{6}$"))) { "رمز الدخول يجب أن يتكون من 6 أرقام." }
        require(inviteToken.matches(Regex("^[A-Za-z0-9_-]{40,64}$"))) { "رمز الدعوة غير صالح." }
        request("/api/admin/enroll", "POST",
            JSONObject().put("email", normalizedEmail).put("password", password).put("pin", pin).put("invite_token", inviteToken), null)
    }

    suspend fun setupOwnerPin(email: String, password: String, bootstrapSecret: String, pin: String) = withContext(Dispatchers.IO) {
        val normalizedEmail = email.trim().lowercase()
        require(normalizedEmail.contains("@")) { "اكتب بريدًا إلكترونيًا صحيحًا." }
        require(password.isNotEmpty()) { "اكتب كلمة المرور الحالية." }
        require(bootstrapSecret.length >= 32) { "رمز التهيئة يجب أن يكون 32 حرفًا على الأقل." }
        require(pin.matches(Regex("^[0-9]{6}$"))) { "رمز الدخول الثابت يجب أن يتكون من 6 أرقام." }
        request(
            "/api/admin/pin/setup",
            "POST",
            JSONObject().put("email", normalizedEmail).put("password", password).put("pin", pin),
            null,
            mapOf("X-SnapDragon-Bootstrap" to bootstrapSecret),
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

    suspend fun prepareLogin(context: Context, email: String, password: String, pin: String): LoginPreparation = withContext(Dispatchers.IO) {
        require(email.isNotBlank()) { "اكتب البريد الإلكتروني" }
        require(password.isNotEmpty()) { "اكتب كلمة المرور" }
        require(pin.matches(Regex("^[0-9]{6}$"))) { "أدخل رمز الدخول الثابت المكوّن من 6 أرقام." }
        val normalizedEmail = email.trim().lowercase()
        val identityPreferences = context.applicationContext.getSharedPreferences("admin_secure_session", Context.MODE_PRIVATE)
        val storedEmail = identityPreferences.getString("admin_email", null)
        val deviceId = if (storedEmail.equals(normalizedEmail, ignoreCase = true))
            identityPreferences.getString("admin_device_id", null) ?: DeviceKeyManager.deviceId(context, normalizedEmail)
        else DeviceKeyManager.deviceId(context, normalizedEmail)

        // Trusted devices start with a one-time challenge; no legacy admin session is issued.
        val challenge = runCatching {
            post("/api/admin/device/challenge",
                JSONObject().put("email", normalizedEmail).put("device_id", deviceId).put("purpose", "login"))
        }.getOrNull()
        if (challenge != null) {
            return@withContext LoginPreparation(
                normalizedEmail, password, pin, "", deviceId, true, true, null, null,
                challenge.getString("challenge_id"), challenge.getString("nonce")
            )
        }

        // A legacy session is allowed only for first-time MFA enrollment. The server
        // rejects this path once TOTP has been enabled; lost/new devices use recovery.
        val response = post("/api/admin/login",
            JSONObject().put("email", normalizedEmail).put("password", password).put("pin", pin))
        val legacyToken = response.optString("_legacy_token")
        require(legacyToken.matches(Regex("^[A-Za-z0-9_-]{40,64}$"))) { "تعذر إنشاء جلسة تهيئة آمنة" }
        val status = get("/api/admin/security/status", legacyToken)
        val mfaEnabled = status.optBoolean("mfa_enabled", false)
        if (mfaEnabled) {
            throw IllegalStateException("هذا الجهاز غير مسجل. استخدم رمز الاسترداد لإضافة جهاز جديد.")
        }
        val setup = post("/api/admin/security/mfa/setup", JSONObject(), legacyToken)
        val uri = setup.getString("provisioning_uri")
        val secret = setup.optString("secret").ifBlank {
            android.net.Uri.parse(uri).getQueryParameter("secret") ?: ""
        }
        require(secret.isNotBlank()) { "تعذر إنشاء مفتاح المصادقة" }
        LoginPreparation(normalizedEmail, password, pin, legacyToken, deviceId, false, false, uri, secret)
    }

    suspend fun finishLogin(context: Context, pending: LoginPreparation, totpCode: String): Credentials = withContext(Dispatchers.IO) {
        require(totpCode.matches(Regex("^[0-9]{6}$"))) { "أدخل رمز المصادقة المكوّن من 6 أرقام." }
        if (!pending.challengeId.isNullOrBlank() && !pending.nonce.isNullOrBlank()) {
            val signature = DeviceKeyManager.signChallenge(
                pending.challengeId, decodeBase64Url(pending.nonce), "login"
            )
            val response = post(
                "/api/admin/device/login",
                JSONObject().put("email", pending.email).put("password", pending.password).put("pin", pending.pin)
                    .put("totp_code", totpCode).put("device_id", pending.deviceId)
                    .put("challenge_id", pending.challengeId).put("challenge_nonce", pending.nonce)
                    .put("device_signature", signature)
            )
            return@withContext credentials(response, pending.email, pending.deviceId)
        }

        require(pending.legacyToken.isNotBlank() && !pending.provisioningUri.isNullOrBlank()) {
            "جلسة التهيئة انتهت. ابدأ تسجيل الدخول من جديد."
        }
        val enrollment = post(
            "/api/admin/security/mfa/verify",
            JSONObject().put("code", totpCode).put("label", Build.MODEL?.take(120) ?: "Android device")
                .put("algorithm", "P-256").put("public_key_pem", DeviceKeyManager.publicKeyPem()),
            pending.legacyToken
        )
        val deviceId = enrollment.getString("device_id")
        context.applicationContext.getSharedPreferences("admin_secure_session", Context.MODE_PRIVATE).edit()
            .putString("admin_email", pending.email).putString("admin_device_id", deviceId).apply()
        val challengeId = enrollment.getString("challenge_id")
        val nonce = enrollment.getString("nonce")
        val signature = DeviceKeyManager.signChallenge(challengeId, decodeBase64Url(nonce), "initial_enrollment")
        val confirmed = post(
            "/api/admin/security/devices/confirm",
            JSONObject().put("device_id", deviceId).put("challenge_id", challengeId)
                .put("nonce", nonce).put("signature", signature).put("totp_code", totpCode)
        )
        credentials(confirmed, pending.email, deviceId, jsonStringList(confirmed, "recovery_codes"))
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
        val normalizedEmail = email.trim().lowercase()
        val deviceId = response.getString("device_id")
        context.applicationContext.getSharedPreferences("admin_secure_session", Context.MODE_PRIVATE).edit()
            .putString("admin_email", normalizedEmail).putString("admin_device_id", deviceId).apply()
        RecoveryPreparation(normalizedEmail, deviceId, response.getString("challenge_id"), response.getString("nonce"), uri, secret)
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
        "media_storage_not_configured" -> "رفع الملفات غير متاح حاليًا. استضف الصورة أو الفيديو على رابط HTTPS مباشر ثم أدخل الرابط هنا."
        "unauthorized" -> "انتهت جلسة الأدمن أو أن الجهاز غير مسجل. سجّل الدخول مرة أخرى."
        "origin_not_allowed" -> "عنوان واجهة الإدارة غير متطابق مع إعداد السيرفر."
        "bootstrap_already_used" -> "حساب المالك موجود بالفعل. استخدم تسجيل الدخول بدل إنشاء حساب جديد."
        "invalid_credentials" -> "البريد أو كلمة المرور أو رمز الدخول الثابت غير صحيح."
        "mfa_required" -> "المصادقة الثنائية مفعّلة، لكن هذا الجهاز غير مسجل. استخدم رمز الاسترداد لإضافة جهاز موثوق."
        "invalid_mfa_code" -> "رمز المصادقة غير صحيح أو انتهت صلاحيته."
        "invalid_device_proof" -> "تعذر إثبات هوية هذا الجهاز. أعد تسجيل الدخول أو استخدم الاسترداد."
        "pin_setup_rejected" -> "تعذر إعداد رمز الدخول. تحقق من البريد وكلمة المرور ورمز التهيئة."
        "pin_setup_not_authorized" -> "رمز التهيئة من Cloudflare غير صحيح."
        "pin_setup_unavailable" -> "إعداد رمز الدخول غير متاح؛ تحقق من إعداد مفتاح الحماية السري في Worker."
        "pin_already_configured" -> "رمز الدخول الثابت تم إعداده بالفعل."
        else -> "خدمة الإدارة رجعت HTTP $httpStatus" + (errorCode?.let { " ($it)" } ?: "")
    }
)