# SnapDragon - PROJECT STATE (read this first, every new chat)

SnapDragon is the owner's own app, rebased on the SnapTube APK while retaining SnapDragon branding and services.

## Architecture
1. Android APK - the original on-device extraction and download pipeline from the base APK is the video engine. Preserve the native extractor, JavaScript bridge, selected Format handling, DownloadRequest creation, task manager, and on-device file saving.
2. Cloudflare Worker (snapdragon.bbtt77290.workers.dev) - app configuration, release/update metadata, ads, notifications, and Admin APIs backed by D1. It is NOT part of video extraction or media downloading.
3. Admin Android + dashboard - manage SnapDragon's first-party ad placements and platform settings through Cloudflare/D1.

## Download architecture — authoritative
- Match the original SnapTube on-device flow, not the old Railway/Worker relay flow.
- The base APK already contains the native extractor and download manager. Keep them intact and use their original direct media URL handoff.
- Preserve the original extraction bridge: `com/snaptubeapp/videoextractor/`, `com.snaptubeapp.videoextractor.jsbridge.JavaScriptEnvironment`, and `o/td5.smali`.
- Preserve the selected-format download handler `o/fvb.smali:x1(VideoInfo, Format, boolean)` and the original DownloadRequest/task-manager path.
- Do NOT inject `RailwayVideoExtractor`, rewrite selected media URLs through a proxy, or add a server-side/backup extractor.
- Do NOT use `/api/app/video/extract`, `/api/app/video/download`, `/api/app/video/audio`, or `/api/app/video/download-url` for customer downloads.
- Video extraction, direct URL handling, download execution, and file saving remain on-device.

## Hard rules
- Keep SnapDragon branding, package identity, owned Worker APIs, and Admin-controlled ads.
- No SnapTube backend hosts, old telemetry hosts, or direct third-party ad-network hosts may remain in the customer APK.
- Ads: the app reads first-party ads/config from the Worker; the Admin panel controls what shows.
- ONE change per commit. After each change: run the relevant validation gates, then test on a phone.
- Never edit main directly for experiments. Work on a branch; merge only when gates pass.
- Never delete tags/releases or rewrite Git history.
- Do not add a fallback or alternate download route. The original on-device SnapTube download path is the only video path.
- Always decode the base APK fresh before building; do not reuse stale `apk_work` output.

## Rebase procedure
1. Verify the base APK parts, total size, and SHA-256.
2. Decode the base APK fresh.
3. Apply identity, SnapDragon server redirects, and ads changes.
4. Leave the original extractor and downloader unchanged; do not apply an extractor relay patch.
5. Run `scripts/verify-gates.sh` and the APK release workflow checks. Stop on any failed matcher or gate.
6. Test extraction, quality selection, download start, task progress, completed file, and visibility in My Files on a device before release.

## Status log (append, never rewrite)
- 2026-12-09: Restarted clean rebase on the verified three-part base APK.
- 2026-12-11: Replaced the Railway selected-URL relay design with the original on-device SnapTube extraction and download flow. APK/device verification remains pending.
