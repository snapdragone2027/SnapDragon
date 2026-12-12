package com.snapdragon.customer.extractor

import java.net.URI
import org.junit.Assert.assertTrue
import org.junit.Test

class ProviderCoverageTest {
    @Test fun youtubeAdapterRecognizesPublicHosts() {
        val provider=YouTubePageExtractor()
        assertTrue(provider.supports(URI("https://www.youtube.com/watch?v=abc")))
        assertTrue(provider.supports(URI("https://youtu.be/abc")))
    }
    @Test fun tiktokAdapterRecognizesPublicHosts() {
        val provider=TikTokPageExtractor()
        assertTrue(provider.supports(URI("https://www.tiktok.com/@creator/video/123")))
        assertTrue(provider.supports(URI("https://vm.tiktok.com/abc/")))
    }
    @Test fun vimeoAdapterRecognizesPublicHosts() {
        val provider=VimeoPageExtractor()
        assertTrue(provider.supports(URI("https://vimeo.com/12345678")))
        assertTrue(provider.supports(URI("https://player.vimeo.com/video/12345678")))
    }
}
