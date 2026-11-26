# Reference 2 — Legacy URL Role Classification (Protected-Feature Check)

Date: 2026-11-26
Branch: admin/dashboard-update-release
Evidence source: corrected static call-site artifact from workflow run 45785263401.
Artifact SHA-256: cb71433ba98fd1d3b9ee6fbc9f6b05941bbf031d7a0e03f58dd7eef607ce546b

## Critical scope correction

The previously listed `/detail`, `/watch`, and `/zendesk/feedback` URLs are not approved changes. Their observed call sites connect directly to protected feature groups. Changing them now would violate the user's explicit instruction to preserve all six feature groups exactly.

No URL or APK code was changed.

## URL-by-URL explanation

### 1. `http://www.snaptubeapp.com/detail`
- Observed in: `com/snaptube/premium/fragment/WebViewFragment.java`, line 53.
- What it does: constructs an Android VIEW intent URI and passes the source video URL plus a SnapTube video ID. It appears to route to the app's own video-detail handling, not simply open an unrelated marketing website.
- Protected dependency: video details and associated video data/quality behavior.
- Decision: KEEP unchanged for now.
- Possible future replacement: only if a complete SnapDragon-owned internal detail route is implemented and verified to preserve the same video parameters and behavior. No replacement URL is approved yet.

### 2. `https://snaptubeapp.com/watch` and `https://www.snaptubeapp.com/watch`
- Observed in: `VideoWebViewFragment.java`, `SearchResultCardBuilder.java`, search provider classes, and `o/ti9.java`.
- What it does: constructs VIEW intents carrying the video URL and sometimes query/source/video ID metadata. One call explicitly pins the intent to `activity.getPackageName()`, which is strong evidence that this host/path participates in in-app routing.
- Protected dependency: playback, search result opening, and video navigation. These overlap directly with protected feature groups.
- Decision: KEEP unchanged.
- Possible future replacement: no replacement until an equivalent internal route is proven to preserve playback and search behavior. A simple domain substitution is unsafe.

### 3. `https://snaptubeapp.com/zendesk/feedback`
- Observed in: `FcmService.java` and `o/bzc.java`.
- What it does: builds a notification click intent containing feedback ticket/author/email parameters, so a user can open a feedback reply.
- Protected dependency: notifications and their click behavior.
- Decision: KEEP unchanged under the current scope. This is part of the protected notifications feature even though Zendesk is an external support destination.
- Possible future replacement: only as a separately approved support-system migration with equivalent ticket lookup and notification click behavior. Not part of the current change set.

## Additional legacy route patterns found

The same inventory contains internal routes for:
- `/watch`: opening videos from search cards and other sources.
- `/list/youtube/playlist`: opening playlist lists.
- `/tab/youtube/channel` and `/list/youtube/channel/featured`: opening channel tabs/lists.
- `/whatsapp`: an intent route to the app's WhatsApp Status Activity.
- `/watch?v=%s`: default share URL format stored in app preferences.

These routes are not automatically backend endpoints. Many are internal app navigation identifiers encoded as HTTPS URIs. Playlist/channel routes overlap protected search/list behavior; WhatsApp route is a feature route and should not be changed without a separate scope decision.

## Current disposition

| Item | Purpose | Decision |
|---|---|---|
| `/detail` | Video detail navigation | Keep |
| `/watch` | Video playback/navigation | Keep |
| `/zendesk/feedback` | Feedback notification destination | Keep |
| Playlist/channel routes | Search/list navigation | Keep |
| WhatsApp status intent route | Opens in-app status feature | Keep |
| Share URL format | Creates shareable video links | Keep pending separate share-scope review |

## Safe next work

Continue auditing only items outside the six protected groups: app branding/assets, ad SDK initializers and consent/configuration, app-owned analytics, and Firebase/crash reporting. Treat every candidate URL as a route until its intent-filter and receiving activity are mapped. Do not bulk-replace the SnapTube domain.
