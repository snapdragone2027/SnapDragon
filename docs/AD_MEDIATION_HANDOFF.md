# SnapDragon ad integration handoff

Status: integration seam prepared; provider SDK and publisher credentials intentionally not connected.

## What is ready
- A SnapDragon-owned D1 record stores the provider-neutral ad configuration.
- Authenticated customer apps read it from `GET /api/client/ads/config`.
- The admin API reads/updates it at `GET/PATCH /api/admin/ads/config`.
- The default configuration is disabled and fails closed. No third-party ad SDK, app ID, placement ID, or legacy Falconnet URL is used by the new `customer-android` app.
- The Android client retrieves the configuration as a separate object; this is the handoff point for a future provider-specific SDK adapter.

## Configure later
After creating and approving a publisher account with an ad network, use the admin API with the admin Bearer session token:

```json
{
  "enabled": true,
  "provider": "your-provider-slug",
  "app_id": "YOUR_PUBLIC_APP_ID",
  "placements": {
    "home": "YOUR_HOME_PLACEMENT_ID",
    "player": "YOUR_PLAYER_PLACEMENT_ID"
  },
  "consent_required": true
}
```

Send that JSON as `PATCH /api/admin/ads/config`. Use only IDs issued for your own publisher account. Do not send private API keys or secrets to the Android app. The API validates that provider, app ID, and at least one placement exist before enabling the config.

## Important boundary
This does not yet display monetized network ads or generate revenue. A provider-specific Android SDK/adapter, consent flow, ad-format callbacks, test-device verification, and live publisher approval are still required. The new app currently has no legacy InMobi/Pangle/Pubnative SDK dependency. The decompiled third-party APK has no original Android source in this repository, so its bundled legacy providers cannot honestly be claimed removed from that binary. Its six protected feature groups remain untouched.

The existing `platform_ad_campaigns` are SnapDragon-managed promotional cards, not paid ad-network inventory; they are a separate feature and do not create publisher revenue.
