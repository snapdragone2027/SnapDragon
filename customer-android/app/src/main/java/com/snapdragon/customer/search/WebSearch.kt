package com.snapdragon.customer.search

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.OkHttpClient
import okhttp3.Request
import org.jsoup.Jsoup
import java.net.URLEncoder
import java.nio.charset.StandardCharsets

data class SearchHit(val title: String, val url: String, val snippet: String, val thumbnailUrl: String? = null)

class WebSearch(private val client: OkHttpClient = OkHttpClient()) {
    suspend fun search(query: String): List<SearchHit> = withContext(Dispatchers.IO) {
        require(query.isNotBlank()) { "Enter a search query." }
        val encoded = URLEncoder.encode(query.trim(), StandardCharsets.UTF_8.name())
        val request = Request.Builder().url("https://html.duckduckgo.com/html/?q=$encoded")
            .header("User-Agent", "Mozilla/5.0 (Linux; Android 14) SnapDragon/1.0").build()
        client.newCall(request).execute().use { response ->
            require(response.isSuccessful) { "Search failed: HTTP ${response.code}" }
            Jsoup.parse(response.body?.string().orEmpty()).select(".result").mapNotNull { item ->
                val link = item.selectFirst(".result__a") ?: return@mapNotNull null
                val url = link.absUrl("href").ifBlank { link.attr("href") }
                if (!url.startsWith("https://") && !url.startsWith("http://")) return@mapNotNull null
                SearchHit(link.text().ifBlank { url }, url, item.selectFirst(".result__snippet")?.text().orEmpty())
            }.distinctBy { it.url }.take(30)
        }
    }
}
