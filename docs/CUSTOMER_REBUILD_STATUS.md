# SnapDragon customer rebuild — implementation status

## Source baseline
- Reference APK: SnapTube 7.65.1.76571501
- Package: com.snaptube.premium
- APK size: 30,409,307 bytes
- APK SHA-256: 4b21af96d5d33ba856b3cc127ed9ee07e782cae67d8b6e5d0cc670da1ba6d7fb
- Semantic analysis archive SHA-256: a06edcd3f0fb1c37860e5175b2924c44a9ee364315ea3e7255b51cf2bc07c42e
- Both source artifacts were verified against their expected hashes. The APK is a behavioral/architecture reference; its package, binaries, SDKs, signing keys and private service endpoints are not reused.

## New application
- Android application ID: com.snapdragon.customer
- Native Kotlin + Jetpack Compose project: customer-android/
- Independent dark UI, home, browser, search, player, downloads, library/history and settings.
- Browser enables JavaScript for modern sites but disables file/content access and mixed content; no JavaScript bridge is exposed.
- WebView resource monitoring surfaces direct MP4/WebM and HLS/DASH manifest candidates.

## Extractor coverage
- YouTube: parses public ytInitialPlayerResponse; accepts direct format URLs and exposed HLS/DASH manifests. Encrypted signatureCipher values requiring the player's JavaScript decipher are intentionally not guessed. No account cookies, PoToken service or SnapTube endpoint is used.
- TikTok: parses public __UNIVERSAL_DATA_FOR_REHYDRATION__/SIGI_STATE video metadata and exposed CDN URLs.
- Vimeo: reads the public player config and returns progressive, HLS and DASH variants.
- Generic pages: Open Graph, HTML video/source elements, JSON-LD VideoObject and exposed media URLs in page markup.
- Provider routing falls back to generic page parsing if a site adapter returns no candidates.
- These adapters cover public, non-DRM media only. A site's anti-bot/login/DRM changes can prevent extraction; no success is claimed for protected streams.

## Search and playback
- YouTube search parses public ytInitialData video renderers.
- General web search uses DuckDuckGo HTML results.
- Media3 ExoPlayer includes HLS and DASH playback modules.
- Player uses the same Media3 cache as offline adaptive downloads.

## Download subsystem
- Direct HTTP(S) files: Android DownloadManager, request headers, safe file names, local SQLite task history and live status queries.
- HLS/DASH: Media3 DownloadService + DownloadManager + SimpleCache, persistent queue, notification, progress state in SQLite, and shared cache for offline playback.
- Adaptive stream quality selection is currently delegated to Media3's default all-stream download behavior; per-track quality selection and MP4 audio/video muxing remain future work.

## First-party SnapDragon platform
- Customer app connects only to the SnapDragon Worker at https://snapdragon-cloud-platform-2026.bbtt77290.workers.dev.
- Integrated endpoints: /api/app/config, /api/app/ads, /api/app/release, /api/app/notifications, and ad impression/click events.
- The app's placement registry contains all 17 canonical placements. UI slots are currently wired for home, browser, search/feed, video details/player, and download/library surfaces. Launch/utility interstitial placements still need dedicated UI flows.
- Ads are first-party inventory only; empty response means no ad is rendered. No SnapTube ad network or SDK is included.

## Not yet complete / not verified
- Customer sign-up/login/account sessions are not implemented. The current platform API has admin authentication, but no customer-account API.
- Per-site YouTube signature decipher and PoToken handling are not implemented.
- Audio-only extraction, multi-part muxing, playlist/batch workflows, bookmark management, richer library file operations, and per-format adaptive stream selection remain outstanding.
- Admin Android and dashboard integration are not part of this customer app commit set; existing platform admin code remains separate.
- GitHub Actions build/test has not run yet. The branch has not been advanced to these prepared commits; CI will run after the final branch push.
- No APK has been built, signed, installed, or released in this milestone.

## Independence boundary
No SnapTube hosts, credentials, private APIs, package namespace, analytics/ad SDK, updater, signing material or service dependencies are included. Site extraction requests go directly to the relevant public video page/CDN; app configuration, ads, releases and notifications use the SnapDragon Worker.
