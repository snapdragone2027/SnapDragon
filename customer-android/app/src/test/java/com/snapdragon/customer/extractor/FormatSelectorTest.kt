package com.snapdragon.customer.extractor

import org.junit.Assert.assertEquals
import org.junit.Test

class FormatSelectorTest {
    private fun option(height: Int, bitrate: Long) = FormatOption(
        MediaCandidate("https://page", "https://media/$height", "clip", "video/mp4", "test"),
        height * 16 / 9, height, bitrate, false, true
    )
    @Test fun choosesHighestAvailableWithinLimit() {
        val options = listOf(option(360, 500_000), option(720, 1_500_000), option(1080, 3_000_000))
        assertEquals(720, FormatSelector.best(options, 720)?.height)
    }
    @Test fun sortsByResolutionThenBitrate() {
        val options = listOf(option(720, 1_000_000), option(1080, 2_000_000), option(720, 2_000_000))
        assertEquals(listOf(1080, 720, 720), FormatSelector.ordered(options).map { it.height })
    }
}
