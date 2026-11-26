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

class AdminManagementApi(private val baseUrl: String = BuildConfig.API_BASE_URL) {
    suspend fun list(kind: String, token: String): List<JSONObject> = withContext(Dispatchers.IO) {
        val body = request("/api/admin/$kind?limit=100", "GET", token)
        val rows = body.optJSONArray(kind) ?: org.json.JSONArray()
        (0 until rows.length()).map { rows.getJSONObject(it) }
    }
    suspend fun create(kind: String, token: String, values: JSONObject): String = withContext(Dispatchers.IO) {
        request("/api/admin/$kind", "POST", token, values).optString("id")
    }
    suspend fun setStatus(kind: String, id: String, status: String, token: String) = withContext(Dispatchers.IO) {
        request("/api/admin/$kind/$id", "PATCH", token, JSONObject().put("status", status))
    }
    private fun request(path: String, method: String, token: String, payload: JSONObject? = null): JSONObject {
        require(token.isNotBlank()) { "جلسة الأدمن غير موجودة." }
        val origin = baseUrl.trim().trimEnd('/')
        require(origin.startsWith("https://", true)) { "عنوان السيرفر الآمن غير مضبوط." }
        val parsed = URL(origin)
        require(parsed.userInfo == null && parsed.query == null && parsed.ref == null)
        val connection = (URL(origin + path).openConnection() as HttpURLConnection).apply {
            requestMethod = method
            connectTimeout = 10000
            readTimeout = 15000
            setRequestProperty("Accept", "application/json")
            setRequestProperty("Authorization", "Bearer $token")
            useCaches = false
            if (payload != null) { doOutput = true; setRequestProperty("Content-Type", "application/json; charset=utf-8") }
        }
        try {
            if (payload != null) OutputStreamWriter(connection.outputStream, Charsets.UTF_8).use { it.write(payload.toString()) }
            val status = connection.responseCode
            val stream = if (status in 200..299) connection.inputStream else connection.errorStream
            val text = stream?.let { BufferedReader(InputStreamReader(it, Charsets.UTF_8)).use { reader -> reader.readText() } }.orEmpty()
            if (status !in 200..299) throw AdminApiException(status)
            return JSONObject(text)
        } finally { connection.disconnect() }
    }
}
