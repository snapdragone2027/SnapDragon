package com.snapdragon.customer.extractor

class ExtractorCoordinator(
    private val providers: List<SiteExtractor> = listOf(
        YouTubePageExtractor(),
        TikTokPageExtractor(),
        VimeoPageExtractor(),
        InstagramPageExtractor(),
        FacebookPageExtractor(),
        HtmlMediaExtractor()
    ),
    private val remoteExtractor: SiteExtractor = SnapDragonRemoteExtractor()
) {
    suspend fun extract(pageUrl: String): List<MediaCandidate> {
        val page = runCatching { java.net.URI(pageUrl) }.getOrNull() ?: return emptyList()
        val provider = providers.firstOrNull { candidate ->
            runCatching { candidate.supports(page) }.getOrDefault(false)
        }

        // YouTube page HTML often omits usable streaming formats. Try SnapDragon's
        // first-party yt-dlp service first, then retain the on-device fallback.
        if (provider?.id == "youtube-public-player-response") {
            val remote = runCatching { remoteExtractor.extract(pageUrl) }.getOrDefault(emptyList())
            if (remote.isNotEmpty()) return remote
        }

        val local = if (provider != null) {
            runCatching { provider.extract(pageUrl) }.getOrDefault(emptyList())
        } else {
            emptyList()
        }
        if (local.isNotEmpty()) return local

        val remote = runCatching { remoteExtractor.extract(pageUrl) }.getOrDefault(emptyList())
        if (remote.isNotEmpty()) return remote

        val fallback = providers.firstOrNull { it.id == "html-public-media" }
        return if (fallback != null && fallback !== provider) {
            runCatching { fallback.extract(pageUrl) }.getOrDefault(emptyList())
        } else {
            emptyList()
        }
    }
}
