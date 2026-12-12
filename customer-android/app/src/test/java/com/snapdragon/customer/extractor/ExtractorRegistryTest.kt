package com.snapdragon.customer.extractor

import java.net.URI
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class ExtractorRegistryTest {
    private class HostExtractor(private val host: String) : SiteExtractor {
        override val id = host
        override fun supports(page: URI) = page.host == host
        override suspend fun extract(pageUrl: String) = emptyList<MediaCandidate>()
    }

    @Test fun selectsProviderByHost() {
        val registry = ExtractorRegistry(listOf(HostExtractor("video.example")))
        assertEquals("video.example", registry.providerFor("https://video.example/watch/1")?.id)
    }

    @Test fun returnsNullForUnknownOrInvalidUrl() {
        val registry = ExtractorRegistry(listOf(HostExtractor("video.example")))
        assertNull(registry.providerFor("https://other.example/watch/1"))
        assertNull(registry.providerFor("not a url"))
    }
}
