# SnapDragon customer rebuild — implementation status

## Verified SnapTube reference
- Version: 7.65.1.76571501; package: com.snaptube.premium.
- APK size: 30,409,307 bytes; SHA-256: 4b21af96d5d33ba856b3cc127ed9ee07e782cae67d8b6e5d0cc670da1ba6d7fb.
- Semantic audit ZIP SHA-256: a06edcd3f0fb1c37860e5175b2924c44a9ee364315ea3e7255b51cf2bc07c42e.
- APK and analysis archive were hash-verified. They are architectural references only; no SnapTube package, binary, signing material, private API, SDK or service credential is imported.

## New app
- Native Kotlin/Jetpack Compose, application ID `com.snapdragon.customer`.
- New home, browser, YouTube/web search, player, downloads, library/history and settings surfaces.
- WebView JavaScript and DOM storage enabled for modern sites; file/content access disabled, mixed content blocked, no JavaScript bridge.
- Browser monitors exposed media resources and offers play/download actions.

## Extractors and search
- YouTube public player response: direct progressive/adaptive formats and exposed HLS/DASH manifests; encrypted signature decipher and PoToken are not implemented.
- TikTok public page JSON: SIGI_STATE and __UNIVERSAL_DATA_FOR_REHYDRATION__.
- Vimeo public player config: progressive, HLS and DASH.
- Instagram and Facebook public page metadata/CDN URLs.
- Generic Open Graph, HTML video/source, JSON-LD VideoObject and embedded public media URLs.
- YouTube search parses public ytInitialData; general web search uses DuckDuckGo HTML.
- These are public-page adapters only. Login-only, DRM, protected streams and provider anti-bot challenges are not bypassed.

## Download and playback
- Direct files: Android DownloadManager, HTTP headers, filename handling, SQLite task history and status.
- HLS/DASH: Media3 DownloadService, persistent DownloadManager, cache, notifications and SQLite progress.
- Media3 ExoPlayer uses the same cache for adaptive offline playback.
- YouTube audio-only direct formats are labeled and saved with audio extensions.
- Per-track adaptive quality selection, MP4 audio/video muxing, playlist/batch downloads and richer file-library operations remain outstanding.

## SnapDragon-owned platform
- Base API: `https://snapdragon-cloud-platform-2026.bbtt77290.workers.dev`.
- Integrated config, ads, release metadata, notifications and ad impression/click events.
- All 17 canonical ad placements are registered; current UI has slots for home, browser, search/feed, player/details and download/library. Launch and device-utility placements need dedicated flows.
- Only first-party SnapDragon ad campaigns are rendered. Empty responses leave the slot blank.

## Remaining work and verification
- Customer registration/login/session management is not implemented; existing Worker authentication is for administrators.
- Admin Android/dashboard is separate from this new customer app.
- Adaptive quality selection, audio/video muxing, playlist workflows, full account flows, bookmark/file operations and additional UI polish remain.
- The Actions build/test workflow is prepared but has not run; the prepared commit chain is not yet pushed to the target branch.
- No APK has yet been built, signed, installed or released.

## Independence
SnapDragon talks directly to public provider pages/CDNs for extraction and to its own Worker for app config, ads, updates and notifications. No SnapTube server or credential is in the request path.
