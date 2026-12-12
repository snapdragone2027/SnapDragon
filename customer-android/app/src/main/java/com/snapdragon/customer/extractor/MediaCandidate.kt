package com.snapdragon.customer.extractor

import java.net.URI

data class MediaCandidate(
    val pageUrl: String,
    val mediaUrl: String,
    val title: String,
    val mimeType: String?,
    val source: String,
    val headers: Map<String, String> = emptyMap(),
    val isHls: Boolean = false,
)

interface SiteExtractor {
    val id: String
    fun supports(page: URI): Boolean
    suspend fun extract(pageUrl: String): List<MediaCandidate>
}

class ExtractorRegistry(private val providers: List<SiteExtractor>) {
    fun providerFor(pageUrl: String): SiteExtractor? {
        val uri = runCatching { URI(pageUrl) }.getOrNull() ?: return null
        return providers.firstOrNull { it.supports(uri) }
    }
}
