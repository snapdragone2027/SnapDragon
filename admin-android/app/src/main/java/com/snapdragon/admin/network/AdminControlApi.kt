package com.snapdragon.admin.network

import com.snapdragon.admin.BuildConfig
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.io.BufferedReader
import java.io.InputStreamReader
import java.net.HttpURLConnection
import java.net.URL

class AdminControlApi(private val baseUrl: String = BuildConfig.API_BASE_URL) {
    data class Service(val id: String, val name: String, val kind: String, val status: String, val repository: String?, val publicUrl: String?)
    data class Deployment(val id: String, val serviceName: String, val status: String, val revision: String?, val startedAt: String?, val createdAt: String)

    data class SecurityStatus(val mfaEnabled: Boolean, val deviceRegistered: Boolean)

    suspend fun getSecurityStatus(accessToken: String, deviceId: String): SecurityStatus = withContext(Dispatchers.IO) {
        require(deviceId.isNotBlank())
        val encodedDeviceId = java.net.URLEncoder.encode(deviceId, "UTF-8")
        val response = get("/api/admin/security/status?device_id=$encodedDeviceId", accessToken)
        SecurityStatus(
            mfaEnabled = response.optBoolean("mfa_enabled", false),
            deviceRegistered = response.optBoolean("device_registered", false)
        )
    }

    suspend fun listServices(accessToken: String): List<Service> = withContext(Dispatchers.IO) {
        val rows = get("/api/admin/services", accessToken).optJSONArray("services") ?: return@withContext emptyList()
        (0 until rows.length()).map { i ->
            val item = rows.getJSONObject(i)
            Service(item.optString("service_id"), item.optString("service_name"), item.optString("service_kind"), item.optString("status"), item.optString("repository").takeUnless { it.isBlank() || it == "null" }, item.optString("public_url").takeUnless { it.isBlank() || it == "null" })
        }
    }

    suspend fun listDeployments(accessToken: String, limit: Int = 50): List<Deployment> = withContext(Dispatchers.IO) {
        require(limit in 1..50)
        val rows = get("/api/admin/deployments?limit=$limit", accessToken).optJSONArray("deployments") ?: return@withContext emptyList()
        (0 until rows.length()).map { i ->
            val item = rows.getJSONObject(i)
            Deployment(item.optString("deployment_id"), item.optString("service_name"), item.optString("status"), item.optString("source_revision").takeUnless { it.isBlank() || it == "null" }, item.optString("started_at").takeUnless { it.isBlank() || it == "null" }, item.optString("created_at"))
        }
    }

    private fun get(path: String, accessToken: String): JSONObject {
        require(accessToken.startsWith("sd_at_")) { "انتهت جلسة الإدارة. سجّل الدخول مرة أخرى." }
        val origin = baseUrl.trim().trimEnd('/')
        require(origin.startsWith("https://", ignoreCase = true)) { "عنوان السيرفر الآمن غير مضبوط." }
        val parsed = URL(origin)
        require(parsed.userInfo == null && parsed.query == null && parsed.ref == null)
        require(path.startsWith("/") && !path.contains(".."))
        val connection = (URL(origin + path).openConnection() as HttpURLConnection).apply {
            requestMethod = "GET"; connectTimeout = 10_000; readTimeout = 15_000
            setRequestProperty("Accept", "application/json")
            setRequestProperty("Authorization", "Bearer $accessToken")
            useCaches = false
        }
        try {
            val status = connection.responseCode
            val stream = if (status in 200..299) connection.inputStream else connection.errorStream
            val response = stream?.let { BufferedReader(InputStreamReader(it, Charsets.UTF_8)).use { reader -> reader.readText() } }.orEmpty()
            if (status !in 200..299) throw AdminApiException(status)
            return JSONObject(response)
        } finally { connection.disconnect() }
    }
}