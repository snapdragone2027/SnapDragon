package com.snapdragon.customer.extractor

import com.snapdragon.customer.remote.SnapDragonVideoApi
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.net.URI

class SnapDragonRemoteExtractor : SiteExtractor {
    override val id = "snapdragon-first-party-ytdlp"

    override fun supports(page: URI): Boolean =
        page.scheme in setOf("http", "https") && !page.host.isNullOrBlank()

    override suspend fun extract(pageUrl: String): List<MediaCandidate> = withContext(Dispatchers.IO) {
        val root = SnapDragonVideoApi.extract(pageUrl)
        val formats = root.optJSONArray("formats") ?: return@withContext emptyList()
        val title = root.optString("title").ifBlank { "Video" }
        val thumbnail = root.optString("thumbnail").takeIf(String::isNotBlank)
        val extractor = root.optString("extractor").ifBlank { id }
        val output = linkedMapOf<String, MediaCandidate>()
        for (index in 0 until formats.length()) {
            val item = formats.optJSONObject(index) ?: continue
            val mediaUrl = item.optString("url").takeIf {
                it.startsWith("https://") || it.startsWith("http://")
            } ?: continue
            val protocol = item.optString("protocol").lowercase()
            val mime = item.optString("mime_type").takeIf(String::isNotBlank) ?: when {
                item.optString("ext") == "webm" -> "video/webm"
                item.optString("ext") == "m4a" -> "audio/mp4"
                item.optString("ext") == "mp3" -> "audio/mpeg"
                else -> "video/mp4"
            }
            val hls = protocol.contains("m3u8") || mime.contains("mpegurl", true)
            val dash = protocol.contains("dash") || mime.contains("dash+xml", true)
            val height = item.optInt("height").takeIf { it > 0 }
            val width = item.optInt("width").takeIf { it > 0 }
            val bitrate = (item.optDouble("tbr", item.optDouble("abr", 0.0)) * 1000.0)
                .toLong().takeIf { it > 0 }
            val formatId = item.optString("format_id").ifBlank { index.toString() }
            output.putIfAbsent(mediaUrl, MediaCandidate(
                pageUrl = pageUrl,
                mediaUrl = mediaUrl,
                title = title,
                mimeType = mime,
                source = "$id:$extractor:$formatId",
                headers = mapOf("Referer" to pageUrl, "User-Agent" to "SnapDragon/1.0 Android"),
                isHls = hls,
                isDash = dash,
                thumbnailUrl = thumbnail,
                qualityLabel = item.optString("format_note").takeIf(String::isNotBlank)
                    ?: height?.let { "\${it}p" }
                    ?: if (item.optBoolean("audio_only")) "Audio" else null,
                width = width,
                height = height,
                bitrate = bitrate,
                audioOnly = item.optBoolean("audio_only")
            ))
        }
        output.values.toList()
    }
}
