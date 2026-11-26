package com.snapdragon.client

import org.json.JSONObject

/**
 * Stable SnapDragon-owned ad placement keys.
 * Provider SDKs are attached later through AdProviderAdapter.
 */
enum class AdPlacement(val key:String,val format:AdFormat) {
    SPLASH("splash",AdFormat.INTERSTITIAL),
    HOME("home",AdFormat.NATIVE),
    SEARCH("search",AdFormat.NATIVE),
    PLAYER("player",AdFormat.BANNER),
    DOWNLOAD("download",AdFormat.NATIVE),
    VIDEO_DETAILS_BANNER("video_details_banner",AdFormat.BANNER),
    LAUNCH_INTERSTITIAL("launch_interstitial",AdFormat.INTERSTITIAL),
    DOWNLOAD_REWARDED("download_rewarded",AdFormat.REWARDED)
}

enum class AdFormat { NATIVE, BANNER, INTERSTITIAL, REWARDED }

data class ResolvedAdSlot(
    val placement:AdPlacement,
    val provider:String,
    val appId:String,
    val placementId:String,
    val consentRequired:Boolean
)

/**
 * Resolves only SnapDragon's own config. Disabled, incomplete, or unknown
 * providers fail closed and never fall back to legacy SnapTube endpoints.
 */
object AdPlacementRegistry {
    fun resolve(config:JSONObject?,placement:AdPlacement):ResolvedAdSlot? {
        if(config==null || !config.optBoolean("enabled",false)) return null
        val provider=config.optString("provider").trim()
        val appId=config.optString("app_id").trim()
        val placements=config.optJSONObject("placements") ?: return null
        val placementId=placements.optString(placement.key).trim()
        if(provider.isEmpty() || appId.isEmpty() || placementId.isEmpty()) return null
        return ResolvedAdSlot(
            placement=placement,
            provider=provider,
            appId=appId,
            placementId=placementId,
            consentRequired=config.optBoolean("consent_required",true)
        )
    }
}

/**
 * Provider-specific SDK adapter is intentionally not implemented until
 * the owner supplies an approved publisher account and chooses a network.
 */
interface AdProviderAdapter {
    fun load(slot:ResolvedAdSlot,callbacks:AdCallbacks)
}

interface AdCallbacks {
    fun onLoaded()
    fun onImpression()
    fun onClicked()
    fun onClosed()
    fun onFailed(reason:String?)
}
