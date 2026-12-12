package com.snapdragon.customer.extractor

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.OkHttpClient
import okhttp3.Request
import org.jsoup.Jsoup
import java.net.URI

class HtmlMediaExtractor(
    private val client: OkHttpClient = OkHttpClient.Builder().followRedirects(true).build(),
) : SiteExtractor {
    override val id = "html-public-media"
    override fun supports(page: URI) = page.scheme in setOf("http", "https")

    override suspend fun extract(pageUrl: String): List<MediaCandidate> = withContext(Dispatchers.IO) {
        val request = Request.Builder().url(pageUrl)
            .header("User-Agent", "SnapDragon/1.0 Android").build()
        client.newCall(request).execute().use { response ->
            require(response.isSuccessful) { "Page request failed: HTTP " + response.code }
            val doc = Jsoup.parse(response.body?.string().orEmpty(), response.request.url.toString())
            val title = doc.selectFirst("meta[property=og:title]")?.attr("content")
                ?.takeIf(String::isNotBlank) ?: doc.title().ifBlank { "Video" }
            val urls = linkedMapOf<String, Pair<String, String?>>()
            doc.select("meta[property=og:video], meta[property=og:video:url], meta[name=twitter:player:stream]")
                .forEach { e -> e.attr("content").takeIf(String::isNotBlank)?.let { urls[it] = "metadata" to null } }
            doc.select("video[src], video source[src]").forEach { e ->
                e.absUrl("src").takeIf(String::isNotBlank)?.let {
                    urls[it] = "html-video" to e.attr("type").takeIf(String::isNotBlank)
                }
            }
            urls.mapNotNull { (url, detail) ->
                val (source, mime) = detail
                val uri = runCatching { URI(url) }.getOrNull() ?: return@mapNotNull null
                if (uri.scheme !in setOf("http", "https")) return@mapNotNull null
                MediaCandidate(
                    pageUrl = response.request.url.toString(), mediaUrl = url, title = title,
                    mimeType = mime, source = source,
                    headers = mapOf("Referer" to response.request.url.toString()),
                    isHls = url.substringBefore('?').endsWith(".m3u8", ignoreCase = true),
                )
            }
        }
    }
}
