package com.snapdragon.customer.extractor

import java.net.URI
import org.junit.Assert.assertTrue
import org.junit.Test

class SocialProviderCoverageTest {
    @Test fun instagramPublicPages() {
        assertTrue(InstagramPageExtractor().supports(URI("https://www.instagram.com/reel/abc/")))
    }
    @Test fun facebookPublicPages() {
        assertTrue(FacebookPageExtractor().supports(URI("https://www.facebook.com/watch/?v=123")))
        assertTrue(FacebookPageExtractor().supports(URI("https://fb.watch/abc/")))
    }
}
