package com.snapdragon.customer.extractor

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.OkHttpClient
import okhttp3.Request
import org.json.JSONArray
import org.json.JSONObject
import org.jsoup.Jsoup
import java.net.URI

class TikTokPageExtractor(
    private val client: OkHttpClient = OkHttpClient.Builder().followRedirects(true).build()
) : SiteExtractor {
    override val id = "tiktok-public-page"
    override fun supports(page: URI): Boolean =
        page.host?.lowercase()?.let { it == "tiktok.com" || it.endsWith(".tiktok.com") } == true

    override suspend fun extract(pageUrl: String): List<MediaCandidate> = withContext(Dispatchers.IO) {
        val request = Request.Builder().url(pageUrl)
            .header("User-Agent", "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/120 Mobile Safari/537.36")
            .header("Referer", "https://www.tiktok.com/").build()
        client.newCall(request).execute().use { response ->
            require(response.isSuccessful) { "TikTok page request failed: HTTP ${response.code}" }
            val finalUrl = response.request.url.toString()
            val doc = Jsoup.parse(response.body?.string().orEmpty(), finalUrl)
            val title = doc.selectFirst("meta[property=og:title]")?.attr("content")
                ?.takeIf(String::isNotBlank) ?: doc.title().ifBlank { "TikTok video" }
            val thumbnail = doc.selectFirst("meta[property=og:image]")?.attr("content")
            val candidates = linkedMapOf<String, MediaCandidate>()
            doc.select("script#__UNIVERSAL_DATA_FOR_REHYDRATION__, script#SIGI_STATE").forEach { script ->
                val root = runCatching { JSONObject(script.data()) }.getOrNull() ?: return@forEach
                walk(root, 0) { obj ->
                    val description = obj.optString("desc").ifBlank { title }
                    val author = obj.optJSONObject("author")?.optString("nickname").orEmpty()
                    val video = obj.optJSONObject("video") ?: obj
                    val cover = video.optString("cover").ifBlank { video.optString("originCover") }.ifBlank { thumbnail.orEmpty() }
                    val width = video.optInt("width").takeIf { it > 0 }
                    val height = video.optInt("height").takeIf { it > 0 }
                    val bitRates = video.optJSONArray("bit_rate")
                    if (bitRates != null) {
                        for (i in 0 until bitRates.length()) {
                            val rate = bitRates.optJSONObject(i) ?: continue
                            val addr = rate.optJSONObject("play_addr") ?: rate.optJSONObject("playAddr")
                            val urls = readUrls(addr)
                            urls.forEach { url -> addCandidate(candidates, url, finalUrl, description, cover, width, height,
                                rate.optLong("bit_rate").takeIf { it > 0 }, rate.optString("gear_name").takeIf(String::isNotBlank)) }
                        }
                    }
                    listOf("playAddr", "play_addr", "downloadAddr", "download_addr").forEach { key ->
                        readUrls(video.opt(key)).forEach { url ->
                            addCandidate(candidates, url, finalUrl, description, cover, width, height, null, author)
                        }
                    }
                }
            }
            if (candidates.isEmpty()) {
                doc.select("meta[property=og:video], meta[property=og:video:url]").forEach {
                    addCandidate(candidates, it.attr("content"), finalUrl, title, thumbnail.orEmpty(), null, null, null, null)
                }
            }
            candidates.values.toList()
        }
    }

    private fun addCandidate(
        output: MutableMap<String, MediaCandidate>, url: String, page: String, title: String,
        thumbnail: String, width: Int?, height: Int?, bitrate: Long?, quality: String?
    ) {
        if (!url.startsWith("https://") && !url.startsWith("http://")) return
        val host = runCatching { URI(url).host.orEmpty() }.getOrDefault("")
        if (!host.contains("tiktok", true) && !host.contains("byteoversea", true) &&
            !host.contains("ibytedtos", true) && !host.contains("muscdn", true)) return
        output.putIfAbsent(url, MediaCandidate(
            page, url, title, "video/mp4", id, mapOf("Referer" to page,
                "User-Agent" to "Mozilla/5.0 (Linux; Android 14) SnapDragon/1.0"),
            thumbnailUrl = thumbnail.takeIf(String::isNotBlank),
            qualityLabel = quality ?: height?.let { "${it}p" },
            width = width, height = height, bitrate = bitrate
        ))
    }

    private fun readUrls(value: Any?): List<String> = when (value) {
        is String -> listOf(value)
        is JSONObject -> {
            val array = value.optJSONArray("url_list")
            if (array != null) (0 until array.length()).mapNotNull { array.optString(it).takeIf(String::isNotBlank) }
            else value.optString("url").takeIf(String::isNotBlank)?.let(::listOf).orEmpty()
        }
        is JSONArray -> (0 until value.length()).flatMap { readUrls(value.opt(it)) }
        else -> emptyList()
    }

    private fun walk(value: Any?, depth: Int, visit: (JSONObject) -> Unit) {
        if (depth > 18) return
        when (value) {
            is JSONObject -> {
                visit(value)
                val keys = value.keys()
                while (keys.hasNext()) walk(value.opt(keys.next()), depth + 1, visit)
            }
            is JSONArray -> for (i in 0 until value.length()) walk(value.opt(i), depth + 1, visit)
        }
    }
}
