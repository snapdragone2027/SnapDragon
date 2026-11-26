# Editable SDK — SnapDragon Client Login and Worker Contract Map, Pass 3

Date: 2026-11-26
Branch: `admin/dashboard-update-release`
Baseline artifact: `snapdragon-editable-dex-workspace` (immutable original retained)

## 1. Confirmed safe navigation boundary

The app's settings navigation graph is `res/navigation/setting_tab_navigation.xml`. It currently declares:

- `setting_tab_home` → `SettingsHomeFragment`
- `setting_account_profile` → `MeYouTubeLibraryFragment`
- other destinations for download, notification, language, YouTube history, and theme.

The settings preference click handler in `smali_classes4/com/snaptube/premium/settings/SettingsPreferenceFragment.smali` handles key `setting_account`. When its account-state check succeeds, it navigates to `/setting_account_profile`; otherwise it opens the existing account-entry flow. The destination itself is explicitly `MeYouTubeLibraryFragment`, whose ViewModel is `YtbUserAccountViewModel` and whose login fragment is `YouTubeLoginFragment`.

**Decision:** do not replace, rename, or repurpose `setting_account_profile`, `setting_account`, `MeYouTubeLibraryFragment`, `YouTubeLoginFragment`, or `YtbUserAccountViewModel`. They are the existing YouTube account feature.

`MoreFragment` is a separate social-guide/utility list backed by `MoreViewModel`; it is not proven to be the account-profile entry point. Do not hijack it.

### Safest proposed UI shape (not implemented)

Add a clearly separate SnapDragon account destination and entry, distinct from YouTube account/profile. Candidate placement is a new dedicated item in the app's settings UI, with its own navigation route and fragment/activity. Keep all current setting IDs and YouTube navigation unchanged. Exact resource and click-handler locations still require one final layout/preference XML trace before editing.

## 2. Worker client authentication contract

Worker route implementation: `cloudflare/platform/src/client-auth.ts`.

### Request code

`POST /api/client/auth/request-code`

JSON:
- `email` — required, valid email, max 254 chars.
- `display_name` — optional, max 80 chars.

Success response:
- `status: "ok"`
- `message`
- `expires_in_seconds: 600`

Behavior:
- six-digit email code;
- code expires in 10 minutes;
- a new challenge is rate-spaced to at most one per email per 60 seconds;
- Resend provider credentials stay only in Worker environment;
- do not expose or embed provider secrets in APK.

### Verify code

`POST /api/client/auth/verify-code`

JSON:
- `email`
- `code` — exactly six decimal digits.

Success response:
- `status: "ok"`
- `access_token` — opaque bearer token
- `token_type: "Bearer"`
- `expires_in: 2592000` (30 days)
- `user: { user_id, email, display_name }`

The Worker stores only a SHA-256 hash of the 32-byte random opaque token in D1. Client requests must send `Authorization: Bearer <access_token>`. No password is required or stored by this flow. The client should store the token in Android Keystore-backed encrypted storage, never plain preferences or logs.

### Current user and logout

- `GET /api/client/auth/me` with bearer token returns `{status:"ok", user:{user_id,email,display_name,status}}`.
- `POST /api/client/auth/logout` revokes the presented session token.
- No refresh-token endpoint was found in the inspected client auth module. The session is 30 days; re-authentication is currently the fallback after expiry.

## 3. Device registration contract

Worker route implementation: `cloudflare/platform/src/client-content.ts`.

`POST /api/client/devices/register` requires a valid bearer session and JSON:
- `device_key` — required, 32–256 chars.
- `device_label` — optional, max 80 chars.
- `app_version` — optional, max 32 chars.

Success: `{status:"ok", device_id}`.

The Worker hashes `device_key` before storing it. Proposed client generation: cryptographically random per-install 32-byte key, persisted in Keystore-backed storage and reused for that installation. Do not collect IMEI, phone number, serial number, or other hardware identifiers. The server rejects a device already assigned to a different user or marked unavailable.

## 4. Feed, notification, and ad configuration boundaries

- `GET /api/client/feed` requires bearer auth and returns platform campaigns, notifications, and latest release metadata for application ID `com.snapdragon.client`.
- `POST /api/client/notifications/{id}/read` requires bearer auth.
- `GET /api/client/ads/config` requires bearer auth and returns the platform mediation configuration.

**Important:** the existence of the platform ad-config route is not permission to replace existing developer/provider ad SDKs, ad IDs, placements, consent logic, or monetization. Keep the existing ad stack untouched. Any SnapDragon-owned ad feature must be separately scoped and approved.

The Worker release query is currently keyed to `com.snapdragon.client`. The active SDK package identity must be verified against the editable manifest before using this feed/release route; do not assume the IDs match or change the package ID to force a match.

## 5. Integration mapping

| SnapDragon function | Worker route | Client-side change needed | Existing protected code |
|---|---|---|---|
| SnapDragon email-code login | request-code + verify-code | New dedicated login UI and API client | YouTube login remains separate |
| SnapDragon account/session | auth/me + logout | Keystore-backed token/session manager | Do not reuse YouTube account state |
| SnapDragon device association | devices/register | Per-install random key and device registration | Do not touch legacy device SDKs |
| SnapDragon platform inbox/feed | feed + notification read | New platform-only UI component | Do not alter media feeds/search |
| SnapDragon platform release metadata | feed latest_release | Verify package ID and release policy first | Do not redirect legacy upgrade service |
| SnapDragon-owned ad configuration | ads/config | Not in current scope | Existing ads and monetization stay unchanged |

## 6. Required final pre-edit check

Before any runtime changes, inspect the settings preference XML/resource that defines `setting_account`, its parent screen, and the navigation registration mechanism. Then produce a precise list of new files and the minimal existing files to touch. Keep the new SnapDragon entry additive and separate from the YouTube destination.

## 7. Status

Audit-only. No Smali, XML, manifest, resource, assets, APK, Worker source/runtime, D1 schema/data, secrets, existing endpoints, ads, subscriptions, download/music/TikTok/YouTube features, or production settings were changed. No deployment, APK publication, or merge to `main`.
