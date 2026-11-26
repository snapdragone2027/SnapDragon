# Editable SDK — Exact SnapDragon UI Insertion Point and Change Plan, Pass 4

Date: 2026-11-26
Branch: `admin/dashboard-update-release`

## Confirmed settings resource

The actual settings preference resource is `res/xml/snaptube_settings.xml`.

Relevant entries:
- Line 22: existing `setting_account`, title `@string/title_account`, icon `@drawable/ic_account`.
- Existing setting handler in `SettingsPreferenceFragment` looks up only the `setting_account` key and branches into the YouTube account state/login path.
- `res/navigation/setting_tab_navigation.xml` registers `setting_account_profile` as `MeYouTubeLibraryFragment`.

This confirms the account row is not a generic empty slot: it is the existing YouTube account feature. Do not rename its key, change its icon/title, or redirect its click listener.

## Proposed additive SnapDragon entry (design only)

The least invasive placement is a new, separate preference row in `snaptube_settings.xml`, adjacent to but not replacing `setting_account`. It must use a new unique key such as `snapdragon_account`, new dedicated title/icon resources, and a separate click handler. Its destination must be a new SnapDragon-owned screen/fragment and a new navigation destination. It must not share `setting_account_profile` or any YouTube ViewModel/state.

The SnapDragon screen should own:
- signed-out state: email + optional display name, request code, verify code;
- signed-in state: display name/email and logout;
- device registration state and status;
- clear loading/error states and retry handling.

No Google/YouTube login is required for SnapDragon login. The two account systems remain independent.

## Proposed minimal touch set — pending implementation

Only after the artifact is copied to a new derived working directory:
1. Add a new preference entry and string/icon resources; preserve all current preference entries.
2. Add a new navigation destination and a dedicated SnapDragon account screen.
3. Add a SnapDragon-only HTTP client for the existing Worker routes.
4. Add secure token storage using Android Keystore-backed encryption; never store the bearer token in plain SharedPreferences or logs.
5. Generate and persist a random per-install device key; do not use IMEI/serial/hardware IDs.
6. Add a small isolated account/session repository and view model for this new screen.
7. Verify Worker package/release ID before wiring release metadata; do not alter the APK package identity.
8. Do not wire `/api/client/ads/config` into existing ad SDKs or mediation.

## Files and areas explicitly excluded

- `MeYouTubeLibraryFragment`, `YouTubeLoginFragment`, `YtbUserAccountViewModel`, `setting_account`, and `setting_account_profile`.
- `BaseDragonActivity` developer environment selector and developer-gating logic.
- `o/yo.smali`, `o/qs7.smali`, `o/umb.smali`, push, upgrade, telemetry, extractor and plugin services.
- Existing ad IDs, SDKs, subscriptions, download, music, search, extraction, TikTok, YouTube, and public-site integrations.

## Verification gates

- Confirm the active APK package ID/version from `AndroidManifest.xml`; compare with Worker release lookup key `com.snapdragon.client`. Never change package identity merely to match.
- Confirm route methods, JSON keys, error mapping, token expiry, and logout against Worker source.
- Verify login request throttling and one-time code behavior on a staging environment before a release.
- Verify that a SnapDragon session cannot create or mutate a YouTube session, and vice versa.
- Compare protected Smali/resource fingerprints before and after rebuild.
- Run unsigned build/ZIP integrity and manifest checks; separately report that signing and device runtime tests are still pending unless actually completed.
- No production deploy, D1 migration, secret update, package-ID change, APK publication, or merge to `main` without explicit approval.

## Current status

This is a design and static-trace record only. No app runtime files or server state have been modified.
