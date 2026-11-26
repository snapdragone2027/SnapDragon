package com.snapdragon.client

import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import org.json.JSONObject

/**
 * Provider-neutral Compose insertion point for SnapDragon-owned ad placements.
 *
 * The host intentionally renders nothing unless the owner enables a complete
 * placement config AND a provider renderer is supplied. This keeps the app
 * free of blank ad gaps while networks are not yet activated.
 */
@Composable
fun AdPlacementHost(
    config: JSONObject?,
    placement: AdPlacement,
    renderer: (@Composable (ResolvedAdSlot) -> Unit)? = null
) {
    val slot = remember(config, placement) {
        AdPlacementRegistry.resolve(config, placement)
    }
    if (slot != null && renderer != null) {
        renderer(slot)
    }
}
