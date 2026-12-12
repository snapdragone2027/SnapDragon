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
        val request = Request.Builder().url(pageUrl).header("User-Agent", "SnapDragon/1.0 Android").build()
        client.newCall(request).execute().use { response ->
            require(response.isSuccessful) { "Page request failed: HTTP ${response.code}" }
            val finalUrl = response.request.url.toString()
            val html = response.body?.string().orEmpty()
            val doc = Jsoup.parse(html, finalUrl)
            val title = doc.selectFirst("meta[property=og:title]")?.attr("content")
                ?.takeIf(String::isNotBlank) ?: doc.title().ifBlank { "Video" }
            val urls = linkedMapOf<String, Pair<String, String?>>()
            doc.select("meta[property=og:video], meta[property=og:video:url], meta[name=twitter:player:stream]")
                .forEach { e -> e.attr("content").takeIf(String::isNotBlank)?.let { urls[it] = "metadata" to null } }
            doc.select("video[src], video source[src]").forEach { e ->
                e.absUrl("src").takeIf(String::isNotBlank)?.let { urls[it] = "html-video" to e.attr("type").takeIf(String::isNotBlank) }
            }
            val pattern = Regex("""https?:\\?/\\?/[^\\"'\\s<>]+?\\.(?:m3u8|mpd|mp4|webm|m4v)(?:\\?[^\\"'\\s<>]*)?""", RegexOption.IGNORE_CASE)
            pattern.findAll(html).forEach { match ->
                val normalized = match.value.replace("\\/", "/").replace("\\u0026", "&").replace("&amp;", "&")
                urls.putIfAbsent(normalized, "embedded-resource" to null)
            }
            urls.mapNotNull { (url, detail) ->
                val (source, mime) = detail
                val uri = runCatching { URI(url) }.getOrNull() ?: return@mapNotNull null
                if (uri.scheme !in setOf("http", "https")) return@mapNotNull null
                val clean = url.substringBefore('?').lowercase()
                MediaCandidate(finalUrl, url, title, mime, source, mapOf("Referer" to finalUrl),
                    isHls = clean.endsWith(".m3u8"), isDash = clean.endsWith(".mpd"))
            }
        }
    }
}
