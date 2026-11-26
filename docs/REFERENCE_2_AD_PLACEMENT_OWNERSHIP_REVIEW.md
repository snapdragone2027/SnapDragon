# Reference 2 — Ad Placement Ownership Review (Static)

Date: 2026-11-26
Branch: admin/dashboard-update-release
Evidence: corrected static call-site artifact, workflow run 45785263401; artifact SHA-256 cb71433ba98fd1d3b9ee6fbc9f6b05941bbf031d7a0e03f58dd7eef607ce546b.

## What the app-owned code shows

### A. Splash ad surface
- App class: `com/snaptube/ads/view/SplashAdView.java`.
- Evidence includes requests through `getAdRepositoryService().b(...)`, handling `PubnativeAdModel`, displaying call-to-action/title/description/icon/banner assets, and impression callbacks.
- Purpose: renders the launch/splash ad surface and handles its display/click/impression behavior.
- Impact: this is an app-owned ad UI component, not just a bundled SDK class.
- Proposed SnapDragon replacement: if launch ads are retained, replace the provider behind the ad repository while preserving the view contract and click/impression lifecycle. If launch ads are removed, remove the splash-ad presentation path cleanly (not the whole launch screen).
- Status: ad rendering path confirmed; exact upstream placement/config and SDK initialization caller not established.

### B. Video detail ad placement
- App class: `com/snaptube/premium/playback/detail/VideoPlaybackFragment.java`, around lines 1387–1389.
- Evidence: selects `AdsPos.NATIVE_YOUTUBE_DETAILS_BANNER`, checks an enable/config gate, and asks the app ad repository for the placement configuration.
- Purpose: requests a native banner ad associated with the YouTube video-details screen.
- Protected-feature impact: the ad placement is embedded in a screen that also hosts protected video playback/detail behavior. The ad view can only be changed independently; do not modify player, video detail, data provider, or navigation code.
- Proposed SnapDragon replacement: preserve the existing video screen and playback behavior; replace only the isolated ad-placement provider/view after mapping its exact layout and lifecycle.
- Status: placement callsite confirmed; actual ad display and provider response in runtime not proven.

### C. Ad player / interactive ad containers
- App classes: `com/snaptube/ads/view/AdPlayerContainer.java`, `com/snaptube/ads/activity/SplashAdActivity.java`, `com/snaptube/ads/mraid/MraidPresenter.java`.
- Purpose: display and manage interactive/rich-media ad content, including clicks, close, impression, reward and skip callbacks.
- Proposed SnapDragon replacement: if the selected new ad provider supports these formats, implement equivalent adapters. Otherwise remove only those ad formats and their launch points, not generic video playback.
- Status: app-owned ad presentation code confirmed; individual provider/format usage needs call-chain tracing.

## What remains unknown

- Which startup/bootstrap code invokes InMobi and Pangle initialization.
- Which configuration/remote flags select InMobi, Pangle, Pubnative, or other mediated networks for each placement.
- Whether the splash and video-detail placements are enabled for the exact installed APK configuration.
- Consent/privacy gates and whether user data is shared with each ad provider.
- Whether ad removal is the desired product decision or whether SnapDragon will keep monetization.

## Decision

No ad SDK or ad placement has been removed or modified. Do not replace InMobi/Pangle globally based only on their initializer classes. The safe unit of migration is each app-owned placement + repository/provider adapter + consent/configuration path. The six protected feature groups remain unchanged.
