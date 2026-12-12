package com.snapdragon.customer.extractor

class ExtractorCoordinator(
    private val providers: List<SiteExtractor> = listOf(YouTubePageExtractor(), TikTokPageExtractor(), VimeoPageExtractor(), InstagramPageExtractor(), FacebookPageExtractor(), HtmlMediaExtractor())
) {
    suspend fun extract(pageUrl: String): List<MediaCandidate> {
        val provider = providers.firstOrNull { candidate ->
            runCatching { candidate.supports(java.net.URI(pageUrl)) }.getOrDefault(false)
        }
        if (provider != null) {
            val result = runCatching { provider.extract(pageUrl) }.getOrDefault(emptyList())
            if (result.isNotEmpty()) return result
        }
        val fallback = providers.firstOrNull { it.id == "html-public-media" }
        return if (fallback != null && fallback !== provider) fallback.extract(pageUrl) else emptyList()
    }
}
