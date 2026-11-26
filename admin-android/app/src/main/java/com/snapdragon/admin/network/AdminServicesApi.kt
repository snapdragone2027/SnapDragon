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

/** Authenticated access to the platform service registry. */
class AdminServicesApi(private val baseUrl: String = BuildConfig.API_BASE_URL) {
    data class Service(
        val id: String,
        val name: String,
        val kind: String,
        val repository: String?,
        val branch: String?,
        val publicUrl: String?,
        val status: String,
        val createdAt: String,
        val updatedAt: String,
    )

    suspend fun list(token: String): List<Service> = withContext(Dispatchers.IO) {
        val body = request("/api/admin/services", "GET", token)
        val rows = body.optJSONArray("services") ?: org.json.JSONArray()
        (0 until rows.length()).map { index ->
            val item = rows.getJSONObject(index)
            Service(
                id = item.getString("service_id"),
                name = item.getString("service_name"),
                kind = item.getString("service_kind"),
                repository = item.optString("repository").takeUnless { it.isBlank() || it == "null" },
                branch = item.optString("branch_name").takeUnless { it.isBlank() || it == "null" },
                publicUrl = item.optString("public_url").takeUnless { it.isBlank() || it == "null" },
                status = item.optString("status", "unknown"),
                createdAt = item.optString("created_at"),
                updatedAt = item.optString("updated_at"),
            )
        }
    }

    suspend fun create(
        token: String,
        name: String,
        kind: String = "worker",
        repository: String? = null,
        branch: String? = null,
        publicUrl: String? = null,
    ): Service = withContext(Dispatchers.IO) {
        require(name.trim().length in 2..64) { "اسم الخدمة لازم يكون من 2 إلى 64 حرفًا." }
        val payload = JSONObject()
            .put("service_name", name.trim())
            .put("service_kind", kind)
        repository?.trim()?.takeIf { it.isNotEmpty() }?.let { payload.put("repository", it) }
        branch?.trim()?.takeIf { it.isNotEmpty() }?.let { payload.put("branch_name", it) }
        publicUrl?.trim()?.takeIf { it.isNotEmpty() }?.let { payload.put("public_url", it) }
        val item = request("/api/admin/services", "POST", token, payload).getJSONObject("service")
        Service(
            id = item.getString("service_id"),
            name = item.getString("service_name"),
            kind = item.getString("service_kind"),
            repository = item.optString("repository").takeUnless { it.isBlank() || it == "null" },
            branch = item.optString("branch_name").takeUnless { it.isBlank() || it == "null" },
            publicUrl = item.optString("public_url").takeUnless { it.isBlank() || it == "null" },
            status = item.optString("status", "configured"),
            createdAt = item.optString("created_at"),
            updatedAt = item.optString("updated_at"),
        )
    }

    private fun request(path: String, method: String, token: String, payload: JSONObject? = null): JSONObject {
        require(token.isNotBlank()) { "جلسة الأدمن غير موجودة." }
        val origin = baseUrl.trim().trimEnd('/')
        require(origin.startsWith("https://", ignoreCase = true)) { "عنوان السيرفر الآمن غير مضبوط." }
        val parsed = URL(origin)
        require(parsed.userInfo == null && parsed.query == null && parsed.ref == null)
        val connection = (URL(origin + path).openConnection() as HttpURLConnection).apply {
            requestMethod = method
            connectTimeout = 10_000
            readTimeout = 15_000
            setRequestProperty("Accept", "application/json")
            setRequestProperty("Authorization", "Bearer $token")
            useCaches = false
            if (payload != null) {
                doOutput = true
                setRequestProperty("Content-Type", "application/json; charset=utf-8")
            }
        }
        try {
            if (payload != null) {
                OutputStreamWriter(connection.outputStream, Charsets.UTF_8).use { it.write(payload.toString()) }
            }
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
