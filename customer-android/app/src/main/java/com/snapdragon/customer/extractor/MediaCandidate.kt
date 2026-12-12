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
    val isDash: Boolean = false,
    val thumbnailUrl: String? = null,
    val qualityLabel: String? = null,
    val width: Int? = null,
    val height: Int? = null,
    val bitrate: Long? = null,
    val audioOnly: Boolean = false,
) {
    val isAdaptive: Boolean get() = isHls || isDash
}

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
