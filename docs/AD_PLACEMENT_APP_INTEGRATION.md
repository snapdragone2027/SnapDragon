# SnapDragon Android Ad Placement Integration

## Implemented in the customer app

- `ClientApi.feed()` retrieves the authenticated SnapDragon ad configuration from `GET /api/client/ads/config`.
- The response is carried as `ClientFeed.adConfig`.
- `AdPlacementRegistry.resolve()` validates the owner-controlled config and returns a slot only when it is enabled and complete.
- `AdPlacementHost` is the Compose insertion point. It renders only when both a valid slot and a provider renderer are supplied.
- The signed-in customer home screen now calls `AdPlacementHost` for the `home` placement.

## Deliberately inactive until publisher setup

No provider SDK or renderer is included yet. The default config remains disabled, so the host renders no blank space and makes no ad request. This is intentional until the owner supplies an approved publisher account, app ID, placement IDs, and consent requirements.

## Reserved placement keys

The registry preserves these SnapDragon-owned keys for their matching screens/components:

- `splash` — launch/splash surface
- `home` — signed-in home surface (host wired)
- `search` — search results surface
- `player` — playback surface
- `download` — download flow surface
- `video_details_banner` — video details banner surface
- `launch_interstitial` — launch transition
- `download_rewarded` — optional rewarded action

The current customer Android source does not yet contain dedicated search, player, or download feature screens. Their keys are registered, but no UI integration is claimed for screens that do not exist in this app yet.

## Safety boundaries

- Do not add legacy SnapTube/Falconnet/Pubnative/InMobi/Pangle credentials or endpoints.
- Do not put publisher secrets in the APK.
- Do not display fake ads or simulate revenue.
- Keep the six protected video/search/settings/service-check/signature/notification-update-favorites functions untouched.
- This phase integrates the owner-controlled route and Compose host only. Network SDK activation and revenue validation are a later phase.
