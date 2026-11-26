# SnapDragon — Ad placement routes and legacy separation

Branch: `admin/dashboard-update-release`

## Required end-to-end path

1. **Admin website / control panel** — an authenticated admin configures the approved publisher network, public app ID, and placement IDs.
2. **SnapDragon admin API** — `PATCH /api/admin/ads/config` validates and stores the configuration. `GET /api/admin/ads/config` reads it back.
3. **SnapDragon D1** — `platform_ad_mediation_config` stores one provider-neutral configuration record. Default is disabled.
4. **Customer app** — after login, it reads `GET /api/client/ads/config`. No ad credentials are embedded in the APK.
5. **Placement registry** — `AdPlacementRegistry` resolves a known SnapDragon placement key to the configured placement ID. Missing/disabled values return no slot.
6. **Provider adapter** — a network-specific Android SDK adapter will load the requested format and report load, impression, click, close, and failure callbacks.
7. **Revenue reporting** — impressions and earnings are reported by the selected ad network's publisher dashboard. SnapDragon's campaign feed is not paid network inventory.

## Stable SnapDragon placement keys

| Key | Intended screen/location | Format |
|---|---|---|
| `splash` | App launch / splash | Interstitial |
| `home` | Home feed | Native |
| `search` | Search results | Native |
| `player` | Video player screen | Banner |
| `download` | Download screen | Native |
| `video_details_banner` | Video details area | Banner |
| `launch_interstitial` | Launch transition | Interstitial |
| `download_rewarded` | Optional rewarded action | Rewarded |

These are stable routing names, not claims that every corresponding feature screen is already implemented in the current customer app. A slot is displayed only after that screen exists, the owner configures a real placement ID, the SDK adapter is implemented, consent requirements are satisfied, and the provider confirms the ad is ready.

## Configuration contract

`PATCH /api/admin/ads/config`:

```json
{
  "enabled": false,
  "provider": null,
  "app_id": null,
  "placements": {
    "splash": "",
    "home": "",
    "search": "",
    "player": "",
    "download": "",
    "video_details_banner": "",
    "launch_interstitial": "",
    "download_rewarded": ""
  },
  "consent_required": true
}
```

Keep `enabled=false` until the publisher account is approved and all required IDs and SDK setup are verified. Only public app/placement IDs belong here; private publisher secrets never go into the APK or client-readable config.

## Legacy SnapTube boundary

- The new `customer-android` source uses SnapDragon package/namespace and has no legacy SnapTube, Falconnet, Pubnative, InMobi, Pangle, Vungle, or Mintegral SDK dependency.
- The new ad route does not call the legacy Falconnet config URL and does not consume the old Pubnative mediation JSON.
- Old SnapTube ad classes/endpoints inside the decompiled third-party APK have **not** been removed. The APK is not original source code, and blindly deleting its classes or network references could break the six protected feature groups. It must not be represented as cleaned until a controlled rebuild and regression test prove it.
- The six protected feature groups remain unchanged.

## Separate product feature

`platform_ad_campaigns` and `GET /api/client/feed` serve SnapDragon-owned promotional cards. They are not publisher-network ads and do not generate ad-network revenue. Keep that feed separate from the paid SDK placements above.
