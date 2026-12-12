package com.snapdragon.customer.extractor

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.OkHttpClient
import okhttp3.Request
import org.json.JSONArray
import org.json.JSONObject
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
            val thumbnail = doc.selectFirst("meta[property=og:image]")?.attr("content")
                ?.takeIf(String::isNotBlank)
            val candidates = linkedMapOf<String, MediaCandidate>()

            fun add(urlValue: String?, source: String, mime: String? = null, name: String = title,
                    image: String? = thumbnail, width: Int? = null, height: Int? = null, bitrate: Long? = null) {
                if (urlValue.isNullOrBlank()) return
                val absolute = runCatching { URI(finalUrl).resolve(urlValue).toString() }.getOrNull() ?: return
                val uri = runCatching { URI(absolute) }.getOrNull() ?: return
                if (uri.scheme !in setOf("http", "https")) return
                val clean = absolute.substringBefore('?').lowercase()
                val hls = clean.endsWith(".m3u8")
                val dash = clean.endsWith(".mpd")
                val detectedMime = mime ?: when {
                    hls -> "application/x-mpegURL"
                    dash -> "application/dash+xml"
                    clean.endsWith(".webm") -> "video/webm"
                    clean.endsWith(".mp4") || clean.endsWith(".m4v") -> "video/mp4"
                    else -> null
                }
                val quality = height?.let { "${it}p" }
                candidates.putIfAbsent(absolute, MediaCandidate(
                    finalUrl, absolute, name, detectedMime, source,
                    mapOf("Referer" to finalUrl), hls, dash, image, quality, width, height, bitrate
                ))
            }

            doc.select("meta[property=og:video], meta[property=og:video:url], meta[name=twitter:player:stream]")
                .forEach { add(it.attr("content"), "open-graph") }
            doc.select("video[src], video source[src]").forEach {
                add(it.absUrl("src"), "html-video", it.attr("type").takeIf(String::isNotBlank))
            }
            doc.select("script[type=application/ld+json]").forEach { script ->
                parseJsonLd(script.data(), title, thumbnail, ::add)
            }
            val pattern = Regex("""https?:/{2}[^"'\s<>]+?\.(?:m3u8|mpd|mp4|webm|m4v)(?:\?[^"'\s<>]*)?""", RegexOption.IGNORE_CASE)
            pattern.findAll(html).forEach { match ->
                val normalized = match.value.replace("\\/", "/").replace("&amp;", "&")
                add(normalized, "embedded-resource")
            }
            candidates.values.toList()
        }
    }

    private fun parseJsonLd(
        raw: String, fallbackTitle: String, fallbackImage: String?,
        add: (String?, String, String?, String, String?, Int?, Int?, Long?) -> Unit
    ) {
        fun visit(value: Any?) {
            when (value) {
                is JSONArray -> for (i in 0 until value.length()) visit(value.opt(i))
                is JSONObject -> {
                    val types = value.opt("@type")?.let {
                        when (it) {
                            is JSONArray -> (0 until it.length()).mapNotNull { i -> it.optString(i) }
                            else -> listOf(it.toString())
                        }
                    }.orEmpty()
                    if (types.any { it.equals("VideoObject", true) }) {
                        val name = value.optString("name").ifBlank { fallbackTitle }
                        val image = value.opt("thumbnailUrl")?.let { firstString(it) } ?: fallbackImage
                        val content = value.opt("contentUrl")?.let { firstString(it) }
                        val embed = value.optString("embedUrl").takeIf(String::isNotBlank)
                        val encoding = value.optJSONObject("encoding") ?: value
                        val width = encoding.optInt("width").takeIf { it > 0 }
                        val height = encoding.optInt("height").takeIf { it > 0 }
                        val bitrate = encoding.optLong("bitrate").takeIf { it > 0 }
                        add(content, "json-ld-video-object", encoding.optString("encodingFormat").takeIf(String::isNotBlank),
                            name, image, width, height, bitrate)
                        add(embed, "json-ld-embed", null, name, image, width, height, bitrate)
                    }
                    val graph = value.opt("@graph")
                    if (graph != null) visit(graph)
                }
            }
        }
        runCatching { visit(org.json.JSONTokener(raw).nextValue()) }
    }

    private fun firstString(value: Any): String? = when (value) {
        is JSONArray -> value.optString(0).takeIf(String::isNotBlank)
        is JSONObject -> value.optString("url").takeIf(String::isNotBlank)
        else -> value.toString().takeIf(String::isNotBlank)
    }
}
