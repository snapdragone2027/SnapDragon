# SnapDragon customer rebuild — implementation status

## Verified source reference
- SnapTube reference: version 7.65.1.76571501; package com.snaptube.premium.
- APK size: 30,409,307 bytes; SHA-256: 4b21af96d5d33ba856b3cc127ed9ee07e782cae67d8b6e5d0cc670da1ba6d7fb.
- Semantic analysis ZIP SHA-256: a06edcd3f0fb1c37860e5175b2924c44a9ee364315ea3e7255b51cf2bc07c42e.
- Both artifacts were hash-verified. They are architecture/behavior references only; no SnapTube binary, package namespace, private endpoint, credential, signing key or SDK is reused.

## New customer application
- Native Kotlin + Jetpack Compose; application ID `com.snapdragon.customer`.
- Independent home, browser, YouTube/web search, player, downloads, library/history/bookmarks and settings.
- Browser supports modern JavaScript pages while blocking file/content access and mixed content; no JavaScript bridge is exposed.
- Browser resource monitoring surfaces public MP4/WebM and HLS/DASH URLs for play/download.
- Search results include thumbnails when available. Bookmarks and history persist in SQLite.

## Extraction and search adapters
- YouTube: public `ytInitialPlayerResponse`, progressive formats, audio-only formats and exposed HLS/DASH manifests. Encrypted signature decipher and PoToken handling are not implemented.
- TikTok: public `SIGI_STATE` and `__UNIVERSAL_DATA_FOR_REHYDRATION__` video metadata/CDN URLs.
- Vimeo: public player config, progressive/HLS/DASH variants.
- Instagram and Facebook: public Open Graph metadata and exposed CDN media URLs.
- Generic pages: Open Graph, HTML video/source, JSON-LD VideoObject and visible embedded media URLs.
- YouTube search parses public `ytInitialData`; general web search uses DuckDuckGo HTML.
- These adapters handle public, non-DRM media. They do not bypass login walls, DRM or anti-bot challenges.

## Download and playback
- Direct HTTP(S): Android DownloadManager, Referer/User-Agent headers, filename normalization, notifications, SQLite task history/status and open-file action.
- HLS/DASH: Media3 DownloadService/DownloadManager, persistent SimpleCache, progress persistence, a first-party download-start interstitial slot and offline playback through the same cache.
- Audio-only direct formats receive audio file extensions.
- Adaptive per-track quality selection, audio/video muxing, playlist/batch download and full file-library operations remain outstanding.

## SnapDragon-owned backend
- API origin: `https://snapdragon-cloud-platform-2026.bbtt77290.workers.dev`.
- Integrated first-party config, ad campaigns, ad impression/click events, release metadata and notification feed.
- All 17 canonical ad placement IDs are registered. Current UI wiring covers home, browser, search/feed, player/details, downloads/library and the download-start interstitial. Launch/splash and device-utility placements still need their corresponding flows.
- Ad inventory is first-party SnapDragon only; an empty response leaves the placement blank. No SnapTube ad SDK or external ad fallback is included.

## Outstanding work / validation
- Customer sign-up/login and customer session management are not implemented. Existing Worker authentication is for administrators.
- Device registration and push notifications are not implemented; the current Worker advertises these capabilities as disabled.
- Admin Android/dashboard remain separate from this customer app.
- YouTube decipher/PoToken, richer provider coverage, adaptive track selection, audio/video muxing, playlist workflows and full account flows remain outstanding.
- The GitHub Actions workflow is prepared to assemble, test, lint and upload a debug APK. It has not run yet because the prepared commit chain has not been pushed to `rebase-new-base`.
- No APK has yet been built, signed, installed or released.

## Independence boundary
Provider extraction connects directly to the provider's public page/CDN. App configuration, ads, update metadata and notifications connect to the SnapDragon Worker. No SnapTube server, key or service is in the app request path.
