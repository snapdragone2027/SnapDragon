package com.snapdragon.admin.network

import com.snapdragon.admin.BuildConfig
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONArray
import java.io.BufferedReader
import java.io.InputStreamReader
import java.net.HttpURLConnection
import java.net.URL

/** HTTPS-only audit reader using the Worker keyset-pagination contract. */
class AdminAuditApi(private val baseUrl: String = BuildConfig.API_BASE_URL) {
    data class AuditEvent(val eventId: String, val actorAdminUserId: String?, val action: String, val resourceType: String, val resourceId: String?, val outcome: String, val occurredAt: String)
    data class AuditCursor(val beforeTime: String, val beforeId: String)
    data class AuditPage(val events: List<AuditEvent>, val limit: Int, val nextCursor: AuditCursor?)

    suspend fun listEvents(accessToken: String, limit: Int = 50, cursor: AuditCursor? = null): AuditPage = withContext(Dispatchers.IO) {
        require(accessToken.isNotBlank())
        require(limit in 1..50)
        val origin = baseUrl.trim().trimEnd('/')
        require(origin.startsWith("https://", ignoreCase = true))
        val parsed = URL(origin)
        require(parsed.userInfo == null && parsed.query == null && parsed.ref == null)
        val query = buildString {
            append("limit=").append(limit)
            if (cursor != null) append("&before_time=").append(java.net.URLEncoder.encode(cursor.beforeTime, "UTF-8"))
                .append("&before_id=").append(java.net.URLEncoder.encode(cursor.beforeId, "UTF-8"))
        }
        val connection = (URL("$origin/api/admin/audit?$query").openConnection() as HttpURLConnection).apply {
            requestMethod = "GET"; connectTimeout = 10_000; readTimeout = 15_000
            setRequestProperty("Accept", "application/json")
            setRequestProperty("Authorization", "Bearer $accessToken")
            useCaches = false
        }
        try {
            val status = connection.responseCode
            val stream = if (status in 200..299) connection.inputStream else connection.errorStream
            val responseText = stream?.let { BufferedReader(InputStreamReader(it, Charsets.UTF_8)).use { reader -> reader.readText() } }.orEmpty()
            if (status !in 200..299) throw AdminApiException(status)
            val body = org.json.JSONObject(responseText)
            val rows: JSONArray = body.getJSONArray("events")
            val events = (0 until rows.length()).map { index ->
                val item = rows.getJSONObject(index)
                AuditEvent(item.getString("event_id"), item.optString("actor_admin_id").takeUnless { it == "null" || it.isBlank() },
                    item.getString("action"), item.getString("resource_type"), item.optString("resource_id").takeUnless { it == "null" || it.isBlank() },
                    item.getString("outcome"), item.getString("occurred_at"))
            }
            val next = body.optJSONObject("next_cursor")?.let { AuditCursor(it.getString("before_time"), it.getString("before_id")) }
            AuditPage(events, body.optInt("limit", limit), next)
        } finally { connection.disconnect() }
    }
}