# SnapDragon independent rebuild — source baseline 7.65.1.76571501

## Verified input
- Source artifact: Click_me_to_install_SnapTube_tube_snaptubecom.apk
- Version: 7.65.1.76571501 (versionCode 76571501)
- Size: 30,409,307 bytes
- SHA-256: 4b21af96d5d33ba856b3cc127ed9ee07e782cae67d8b6e5d0cc670da1ba6d7fb
- The original APK was read and hashed; it was not modified.
- Semantic audit archive SHA-256: a06edcd3f0fb1c37860e5175b2924c44a9ee364315ea3e7255b51cf2bc07c42e

## Source architecture findings
1. Extractor registry: PluginProvider constructs site providers and delegates through ExtractorWrapper. SnapDragon now has its own SiteExtractor contract and ExtractorRegistry.
2. Extraction result model: source DownloadInfo carries multiple DownloadPartInfo entries, URLs, request headers, quality, codec, MIME type and extension. The new MediaCandidate models page URL, media URL, title, MIME, source and request headers. Multi-part quality selection remains outstanding.
3. Download tasks: source DownloadTaskRepository and TaskInfoDBUtils separate task persistence and library queries from UI. The first SnapDragon milestone uses Android DownloadManager for durable direct-file transfer. An app-owned persistent queue and segmented HLS/DASH pipeline remain outstanding.
4. Browser: source uses dedicated WebView activities and JavaScript bridge assets. The new browser starts with JavaScript and DOM storage disabled.
5. Playback: source includes player abstractions and Media3/ExoPlayer. Media3 dependencies are included; the player screen is not yet wired.

## Independence boundary
- Application ID: com.snapdragon.customer.
- New native Kotlin/Compose project under customer-android/.
- No SnapTube endpoints, credentials, SDKs, package namespace, updater, ad network or signing material are imported.
- Generic extraction recognizes media URLs explicitly exposed in page metadata or standard video/source elements. It does not claim to handle protected or DRM streams.
- HLS is detected but not queued as a single file. A segmented HLS/DASH implementation is a required milestone.

## Current milestone
This is the first independent customer-app foundation, not a finished SnapTube-equivalent product. It establishes a new UI shell, browser tab, extractor contract/registry, public-page HTML parser and direct-download handoff. CI assembles a debug APK and runs unit tests on rebase-new-base. No signed build or release is produced.
