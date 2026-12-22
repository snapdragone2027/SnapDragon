package com.snapdragon.customer.remote

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONObject
import java.util.concurrent.TimeUnit

object SnapDragonVideoApi {
    private const val BASE_URL = "https://snapdragon.bbtt77290.workers.dev"
    private val client = OkHttpClient.Builder()
        .connectTimeout(12, TimeUnit.SECONDS)
        .readTimeout(45, TimeUnit.SECONDS)
        .callTimeout(55, TimeUnit.SECONDS)
        .build()

    suspend fun extract(url: String): JSONObject = post(
        "/api/app/video/extract",
        JSONObject().put("url", url)
    )

    suspend fun downloadUrl(url: String, formatId: String? = null, audioOnly: Boolean = false): JSONObject {
        val body = JSONObject().put("url", url).put("audio_only", audioOnly)
        if (!formatId.isNullOrBlank()) body.put("format_id", formatId)
        return post("/api/app/video/download-url", body)
    }

    suspend fun downloadUrlString(url: String, formatId: String? = null, audioOnly: Boolean = false): String {
        val result = downloadUrl(url, formatId, audioOnly)
        val path = result.optString("download_url")
        require(path.isNotBlank()) { "SnapDragon did not return a download URL" }
        return if (path.startsWith("https://") || path.startsWith("http://")) path else BASE_URL + path
    }

    private suspend fun post(path: String, payload: JSONObject): JSONObject = withContext(Dispatchers.IO) {
        val request = Request.Builder()
            .url(BASE_URL + path)
            .header("Accept", "application/json")
            .header("User-Agent", "SnapDragon/1.0 Android")
            .post(payload.toString().toRequestBody("application/json; charset=utf-8".toMediaType()))
            .build()
        client.newCall(request).execute().use { response ->
            val raw = response.body?.string().orEmpty()
            if (!response.isSuccessful) {
                val detail = runCatching { JSONObject(raw).optString("detail") }.getOrNull()
                error(detail?.takeIf(String::isNotBlank) ?: "SnapDragon extractor HTTP \${response.code}")
            }
            JSONObject(raw)
        }
    }
}
