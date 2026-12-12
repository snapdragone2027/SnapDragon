package com.snapdragon.customer

import com.snapdragon.customer.remote.AdPlacement
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class AdPlacementTest {
    @Test fun exposesAllSeventeenCanonicalPlacements() {
        val ids=AdPlacement.values().map { it.wireId }
        assertEquals(17,ids.size)
        assertEquals(17,ids.distinct().size)
        assertTrue(ids.contains("START_DOWNLOAD_INTERSTITIAL"))
        assertTrue(ids.contains("NATIVE_YOUTUBE_FEEDSTREAM"))
    }
}
