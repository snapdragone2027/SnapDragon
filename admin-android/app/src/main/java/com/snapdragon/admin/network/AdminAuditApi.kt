package com.snapdragon.admin.network

import com.snapdragon.admin.BuildConfig
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONArray
import java.io.BufferedReader
import java.io.InputStreamReader
import java.net.HttpURLConnection
import java.net.URL

/** HTTPS-only, bounded reader for the administrator audit history contract. */
class AdminAuditApi(
    private val baseUrl: String = BuildConfig.API_BASE_URL,
) {
    data class AuditEvent(
        val eventId: String,
        val actorAdminUserId: String?,
        val action: String,
        val resourceType: String,
        val resourceId: String?,
        val outcome: String,
        val occurredAt: String,
    )

    data class AuditPage(
        val events: List<AuditEvent>,
        val limit: Int,
        val offset: Int,
    )

    suspend fun listEvents(
        accessToken: String,
        limit: Int = 50,
        offset: Int = 0,
    ): AuditPage = withContext(Dispatchers.IO) {
        require(accessToken.isNotBlank()) { "Administrator session is required" }
        require(limit in 1..100) { "Audit page size must be between 1 and 100" }
        require(offset in 0..10_000) { "Audit offset is out of range" }

        val origin = baseUrl.trim().trimEnd('/')
        require(origin.startsWith("https://", ignoreCase = true)) {
            "Secure API address is not configured"
        }
        val parsed = URL(origin)
        require(parsed.userInfo == null && parsed.query == null && parsed.ref == null) {
            "Invalid API address"
        }

        val url = URL("$origin/api/admin/audit?limit=$limit&offset=$offset")
        val connection = (url.openConnection() as HttpURLConnection).apply {
            requestMethod = "GET"
            connectTimeout = 10_000
            readTimeout = 15_000
            setRequestProperty("Accept", "application/json")
            setRequestProperty("X-SnapDragon-Client", "android")
            setRequestProperty("Authorization", "Bearer $accessToken")
            useCaches = false
        }
        try {
            val status = connection.responseCode
            val stream = if (status in 200..299) connection.inputStream else connection.errorStream
            val responseText = stream?.let { input ->
                BufferedReader(InputStreamReader(input, Charsets.UTF_8)).use { it.readText() }
            }.orEmpty()
            if (status !in 200..299) throw AdminApiException(status)

            val body = org.json.JSONObject(responseText)
            val rows: JSONArray = body.getJSONArray("events")
            val events = (0 until rows.length()).map { index ->
                val item = rows.getJSONObject(index)
                AuditEvent(
                    eventId = item.getString("event_id"),
                    actorAdminUserId = item.optString("actor_admin_id").takeUnless { it == "null" || it.isBlank() },
                    action = item.getString("action"),
                    resourceType = item.getString("resource_type"),
                    resourceId = item.optString("resource_id").takeUnless { it == "null" || it.isBlank() },
                    outcome = item.getString("outcome"),
                    occurredAt = item.getString("occurred_at"),
                )
            }
            AuditPage(
                events = events,
                limit = body.getInt("limit"),
                offset = body.getInt("offset"),
            )
        } finally {
            connection.disconnect()
        }
    }
}
