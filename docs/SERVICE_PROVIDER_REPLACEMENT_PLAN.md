# SnapDragon service replacement plan

Status date: 2026-11-28

This plan covers the seven legacy service hosts discovered in the decompiled customer APK. It distinguishes services we can implement from third-party capabilities that require an owned account, provider approval, credentials, or licensed content.

## Current infrastructure verified

- Cloudflare Worker: `https://snapdragon.bbtt77290.workers.dev`
- Worker currently implements customer config and release metadata only: `/api/app/config`, `/api/app/release`, compatibility `/api/app/update`, and `/update`.
- Cloudflare Pages project exists and is deployed: `https://snapdragon-platform.pages.dev`.
- GitHub Releases hosts the signed customer APK.
- The Cloudflare account has no DNS zone/custom domain for a SnapDragon-owned domain.
- R2 API currently returns Cloudflare error 10042: R2 must first be enabled in the Cloudflare Dashboard.
- Cloudflare Stream API currently reports Stream is not enabled for this account.
- The current Worker config explicitly reports push notifications and device registration as disabled.
- The FastAPI `server/` folder is an initial scaffold, not a deployed content/video production API.

## Provider decisions by legacy service

### 1. `api.snaptube.app` — video metadata, stories, content lookup

Observed paths include:
- `/video/simple/list?ids[]=...`
- `/sm-video/c/story/{...}`

Replacement design:
- For YouTube metadata, search and public video details: use the official YouTube Data API v3 behind a SnapDragon server adapter. Store the YouTube API key only as a server-side secret, never in the APK.
- For playback: use the official YouTube embedded player where the source is YouTube.
- For media SnapDragon owns or has explicit distribution rights to: use Cloudflare Stream for encoding/playback and R2 for original/downloadable files.
- Do not implement a generic YouTube video/audio downloader or scrape YouTube. YouTube's API developer policies prohibit downloading/caching audiovisual content or enabling offline playback without prior written approval.

Account / enablement:
- A Google Cloud project with YouTube Data API v3 enabled and an API key with quota restrictions.
- Cloudflare Stream and/or R2 enabled for first-party/licensed content. Both are currently unavailable in this Cloudflare account until enabled in Dashboard.
- Written authorization/licensing for any third-party source that provides downloadable media.

Migration gate:
- Recover the exact legacy response schema and identify which callers require metadata, playback, or downloadable files. Implement and test separate contracts; do not pretend the official YouTube metadata API is a download API.

### 2. `staging.api.snaptube.app` — online configuration and adapters

Observed paths:
- `/onlineConfig/`
- `/v2/onlineConfig`
- `/adapter/v1/`

Replacement design:
- Build first-party SnapDragon config and adapter-catalog endpoints on the existing Worker.
- Keep the exact path, method, query, and response schema only after the legacy schema has been recovered from caller code/fixtures.
- Version the config and adapter catalog; validate signatures/expiry for executable or downloadable plugin resources.
- Keep the current `/api/app/config` endpoint for app bootstrap; it is not a replacement for the old onlineConfig or adapter APIs yet.

Account / enablement:
- No new app required. Cloudflare Worker + D1/KV/R2 are the intended stack.
- R2 is needed only if the adapter system serves downloadable binary resources; it is not enabled yet.

Migration gate:
- Capture exact JSON envelopes, headers, cache rules, adapter metadata and plugin file formats. Do not return guessed placeholder JSON.

### 3. `snaptubeapp.com` / `www.snaptubeapp.com` — in-app pages, web routes, feedback

Observed callers include:
- `/explore/`
- `/detail?`
- `/list/youtube/feed/trending`
- `/list/youtube/channels`
- `/list/youtube/subscription`
- `/list/youtube/watch/tab_recommend?url=...`
- `/client-pages/YouTubePlayer.html`
- `/zendesk/feedback`
- `/search`, `/extract_route`, and other app deep-link entry paths.

Replacement design:
- The deployed SnapDragon Pages site already exists at `https://snapdragon-platform.pages.dev`; no extra website-builder app needs to be installed.
- Expand this site with compatible path handlers and redirect routes only after each path's intended destination and query/fragment behavior are recovered.
- Use a support provider such as Zendesk only if the original feedback workflow truly creates support tickets. Current website support link goes to GitHub Issues; this is not yet proven equivalent to the legacy Zendesk feedback flow.
- Keep Android intent/deep-link identifiers unchanged until the new site routes are validated.

Account / enablement:
- Existing Cloudflare Pages project is available.
- A SnapDragon-owned custom domain is still needed for a branded production hostname. No zone/domain is currently present in the Cloudflare account.
- If Zendesk is selected, a Zendesk account/subdomain and API credentials are required.

Migration gate:
- Recover route destination mappings, HTML/JSON responses, form fields and Zendesk ticket payloads. Verify every route on Android before replacing the host.

### 4. `www.snaptube.com` — official site and short-link redirects

Observed short codes:
- `/nCs0VtlC`
- `/Txsrmthd`
- `/bJs0OtDB`
- `/2xsnPtpp`

Replacement design:
- Implement a SnapDragon redirect registry on the Worker or Pages Functions, preserving path, query string, fragment semantics and status codes.
- The actual destination for each short code must be recovered from the APK's runtime/config or authorized legacy redirect response. Never send every short code to the homepage.
- A custom SnapDragon domain is required for a production URL. The existing `workers.dev` hostname can be used for staging only.

Account / enablement:
- No new app required.
- Domain purchase/ownership and adding the domain as a Cloudflare zone are required before custom DNS and branded redirects can go live.

Migration gate:
- Build a one-to-one redirect table and test all known codes, unknown codes, query parameters and loops.

### 5. `dl-master.snaptube.app` — companion/share APK distribution

Observed path:
- `/installer/snaptube/latest/Click_me_to_install_SnapTube_tube_sns_share.apk`

Replacement design:
- Create a stable SnapDragon download route that redirects to a versioned, signed GitHub Release or R2 object.
- Do not point this legacy companion/share-app route to the customer APK unless package ID, feature purpose and artifact identity are verified; it appears in share-related UI and may be a different helper app.
- If a distinct companion APK is required, its source project and signed artifact must be located first.

Account / enablement:
- GitHub Releases is already available for signed APKs.
- R2 is optional for high-volume controlled file distribution and is currently disabled.

Migration gate:
- Verify package ID, signing certificate, versioning/update policy and the exact app that this URL is supposed to install.

### 6. `staging.push.snaptube.app` — push configuration and device notifications

Observed:
- Push-specific classes and FCM service exist in the APK.
- Push click payloads currently contain legacy in-app feedback/deep-link routes.
- The current SnapDragon Worker reports `push_notifications: false` and `device_registration: false`.

Replacement design:
- Keep Firebase Cloud Messaging (FCM) as the delivery provider because the APK already contains an FCM service and the customer Firebase app config is present.
- Implement authenticated device registration/token refresh and notification-send routes on the SnapDragon Worker.
- Store device tokens securely in D1; send notifications from the server through FCM HTTP v1. Never place a Firebase service-account private key in the APK or source repository.
- Preserve existing notification data fields and deep-link semantics after mapping them to SnapDragon Pages/Worker routes.

Account / enablement:
- Enable Firebase Cloud Messaging API in the existing SnapDragon Firebase/Google Cloud project.
- Create a least-privilege service account with FCM send permission; add its credentials as a Cloudflare Worker secret through the Cloudflare Dashboard (not in chat or GitHub).
- Verify that the Android customer app has the required FCM SDK/config and that token refresh reaches the new registration route.

Migration gate:
- Test token registration, token rotation, single-device send, topic send (if used), notification tap/deep-link routing, invalid-token cleanup and opt-out.

### 7. `callback.ad.snaptube.app` — advertising event callback

Observed path:
- `/v1/event`
- APK also contains ad mediation/measurement references, including PubNative-related SDK model classes and other ad hostnames.

Replacement design:
- Do not assume this is an AdMob callback merely because AdMob has a documented SSV protocol. The original host may belong to a different ad network or mediation layer.
- Identify the SDK that emits the callback and the exact event schema/signature rules.
- If the app uses AdMob rewarded ads, implement the official AdMob SSV contract and verify ECDSA signatures. If the existing network is PubNative or another mediation provider, use that provider's documented callback and account credentials instead.
- If ad measurement is intentionally disabled in the customer build, keep it disabled rather than sending synthetic events.

Account / enablement:
- The chosen ad network/mediation publisher account and its official server callback credentials/configuration are required.
- No new integration should be enabled until the SDK/provider is identified.

Migration gate:
- Verify signature, replay protection, event idempotency, reward policy and privacy/consent requirements. Never accept unsigned client claims as verified ad rewards.

## External actions required from the owner

1. Enable Cloudflare R2 in the existing Cloudflare Dashboard if SnapDragon must host downloadable first-party/licensed files or plugin packages.
2. Enable Cloudflare Stream if SnapDragon must host and transcode first-party/licensed videos.
3. Enable FCM HTTP v1 in the existing Firebase/Google Cloud project and create a server-only service account. Add its credentials as a Cloudflare Worker secret; do not send the private key in chat or commit it to GitHub.
4. Provide/attach a SnapDragon-owned domain to the Cloudflare account before branded DNS/custom domains can be activated. The current account has no zones or registered domain.
5. Confirm the authorized source of downloadable media and identify the exact companion APK expected by the share screen.
6. Identify the ad network account currently used by the APK (the binary contains mediation SDK traces, but the legacy callback hostname alone does not prove the provider).

## Execution order

1. Preserve legacy host references and internal deep links.
2. Implement first-party web pages and redirect registry after destination recovery.
3. Implement remote config and adapter API after exact schema capture.
4. Implement FCM device registration/send flow using the existing Firebase app.
5. Add media metadata/playback and owned-media storage based on official APIs and rights.
6. Identify and implement the exact ad callback provider, or explicitly leave ads disabled.
7. Map the companion APK to a verified signed artifact.
8. Run contract tests and Android end-to-end tests; only then switch each app caller and retire its old host.

No external service is represented as migrated until its provider connection and end-to-end test pass.
