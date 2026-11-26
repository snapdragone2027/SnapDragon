package com.snapdragon.admin.network

import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import com.snapdragon.admin.AdminInstallReceiver
import com.snapdragon.admin.BuildConfig
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest

class AdminUpdateApi(private val baseUrl: String = BuildConfig.API_BASE_URL) {
    data class Update(
        val versionCode: Int,
        val versionName: String,
        val apkUrl: String,
        val sha256: String,
        val releaseNotes: String,
    )

    suspend fun check(): Update? = withContext(Dispatchers.IO) {
        val json = getJson("/api/admin/app-update")
        require(json.optString("applicationId") == "com.snapdragon.admin") {
            "بيانات التحديث لا تخص تطبيق الأدمن."
        }
        val update = Update(
            versionCode = json.getInt("versionCode"),
            versionName = json.getString("versionName"),
            apkUrl = json.getString("apkUrl"),
            sha256 = json.getString("sha256").lowercase(),
            releaseNotes = json.optString("releaseNotes"),
        )
        require(update.versionCode > 0 && update.sha256.matches(Regex("[a-f0-9]{64}"))) {
            "بيانات الإصدار غير صالحة."
        }
        update.takeIf { it.versionCode > BuildConfig.VERSION_CODE }
    }

    suspend fun downloadAndInstall(context: Context, update: Update) = withContext(Dispatchers.IO) {
        require(update.apkUrl.startsWith("/") && !update.apkUrl.startsWith("//")) {
            "رابط ملف التحديث غير صالح."
        }
        val file = File(context.cacheDir, "snapdragon-admin-update.apk")
        val connection = (URL(baseUrl.trimEnd('/') + update.apkUrl).openConnection() as HttpURLConnection).apply {
            requestMethod = "GET"
            connectTimeout = 15_000
            readTimeout = 60_000
            setRequestProperty("Accept", "application/vnd.android.package-archive")
            useCaches = false
        }
        try {
            if (connection.responseCode !in 200..299) error("تعذر تنزيل التحديث.")
            connection.inputStream.use { input ->
                file.outputStream().use { output -> input.copyTo(output) }
            }
        } finally {
            connection.disconnect()
        }
        val digest = MessageDigest.getInstance("SHA-256").digest(file.readBytes())
            .joinToString("") { "%02x".format(it) }
        require(digest == update.sha256) {
            file.delete()
            "فشل التحقق من سلامة ملف التحديث."
        }
        val archiveInfo = if (Build.VERSION.SDK_INT >= 33) {
            context.packageManager.getPackageArchiveInfo(file.absolutePath, PackageManager.PackageInfoFlags.of(0))
        } else {
            @Suppress("DEPRECATION")
            context.packageManager.getPackageArchiveInfo(file.absolutePath, 0)
        }
        require(archiveInfo?.packageName == "com.snapdragon.admin") {
            file.delete()
            "ملف التحديث ليس تطبيق SnapDragon Admin."
        }
        @Suppress("DEPRECATION")
        val archiveVersionCode = if (Build.VERSION.SDK_INT >= 28) archiveInfo.longVersionCode.toInt() else archiveInfo.versionCode
        require(archiveVersionCode == update.versionCode) {
            file.delete()
            "رقم إصدار ملف APK لا يطابق بيانات التحديث."
        }

        val installer = context.packageManager.packageInstaller
        val params = android.content.pm.PackageInstaller.SessionParams(
            android.content.pm.PackageInstaller.SessionParams.MODE_FULL_INSTALL
        )
        val sessionId = installer.createSession(params)
        try {
            installer.openSession(sessionId).use { session ->
                file.inputStream().use { input ->
                    session.openWrite("snapdragon-admin.apk", 0, file.length()).use { output ->
                        input.copyTo(output)
                        session.fsync(output)
                    }
                }
                val intent = Intent(context, AdminInstallReceiver::class.java)
                val pending = android.app.PendingIntent.getBroadcast(
                    context, sessionId, intent,
                    android.app.PendingIntent.FLAG_UPDATE_CURRENT or android.app.PendingIntent.FLAG_MUTABLE
                )
                session.commit(pending.intentSender)
            }
        } catch (error: Exception) {
            installer.abandonSession(sessionId)
            throw error
        }
    }

    private fun getJson(path: String): JSONObject {
        val origin = baseUrl.trim().trimEnd('/')
        require(origin.startsWith("https://", ignoreCase = true))
        val parsed = URL(origin)
        require(parsed.userInfo == null && parsed.query == null && parsed.ref == null)
        val connection = (URL(origin + path).openConnection() as HttpURLConnection).apply {
            requestMethod = "GET"
            connectTimeout = 10_000
            readTimeout = 15_000
            setRequestProperty("Accept", "application/json")
            useCaches = false
        }
        try {
            if (connection.responseCode !in 200..299) error("خدمة التحديث غير متاحة.")
            return JSONObject(connection.inputStream.bufferedReader().use { it.readText() })
        } finally {
            connection.disconnect()
        }
    }
}
