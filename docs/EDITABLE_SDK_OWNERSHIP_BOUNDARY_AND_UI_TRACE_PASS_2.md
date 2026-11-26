# Editable SDK — SnapDragon Ownership Boundary and UI Trace, Pass 2

Date: 2026-11-26
Branch: `admin/dashboard-update-release`
Source: immutable APK-derived editable workspace; audit only.

## Executive result

The inspected SDK is a third-party-derived SnapTube application codebase with developer/vendor namespaces and service origins. The SnapDragon Cloud Worker is a separate platform control plane. No static evidence currently proves that the SDK's developer/vendor services belong to SnapDragon or are controlled by the user. The user's SnapDragon identity and platform ownership must be represented by the SnapDragon Worker, its D1 records, admin identity, app branding/configuration, and a deliberate client integration—not by renaming or blindly replacing third-party hosts.

This is a code-ownership boundary finding, not a legal determination about the people or companies behind the original application.

## UI trace

### MoreFragment

- Source: `smali_classes4/com/snaptube/premium/home/MoreFragment.smali`
- It creates a RecyclerView and attaches a `MoreFragment$a` adapter.
- The adapter binds `MoreViewModel$c` data using `MoreFragment$b`.
- The fragment's resume event reports the `/downloaders` route.
- This is a “More”/utility list and is not confirmed as a SnapDragon account login surface. Its contents are data-driven; no new SnapDragon login route is evidenced here.

### MeYouTubeLibraryFragment

- Source: `smali_classes4/com/snaptube/premium/user/fragment/MeYouTubeLibraryFragment.smali`
- The account action constructs and adds `com.snaptube.premium.fragment.youtube.YouTubeLoginFragment`.
- Its event names include `YouTubeAccount` and `youtube_me_profile`.
- This is a YouTube/Google account surface, not SnapDragon account authentication. It must remain untouched.

### Developer gate

- `AccountKt` is called from `BaseDragonActivity` and `o/lq9`.
- It checks `@dayuwuxian.com` / `@mobiuspace.com` email suffixes and uses `gitlab.mobiuspace.net` connectivity in the non-allowlisted path.
- This is developer/staff gating, not SnapDragon client authentication. Do not turn it into SnapDragon login or silently bypass it.

### Environment selector

- `BaseDragonActivity.U1()` reads preference key `api`, default `online`.
- The app handles `api://staging` and `api://online` to select a legacy environment.
- The selector is consumed by multiple legacy service families. It is not a safe global switch to redirect all traffic to the SnapDragon Worker.

## Ownership and routing decisions

1. SnapDragon-owned functions should use the SnapDragon Worker: platform email-code login/session, SnapDragon account identity, device registration, platform feed/config, platform notifications, admin management, and SnapDragon-owned release metadata.
2. Third-party media-provider and extractor functions remain on their existing provider contracts: downloads, music, video extraction, search, TikTok, YouTube, qualities, subscriptions, and public-site integrations.
3. Developer/vendor functions such as legacy online config, plugin/adapter services, push, upgrade, telemetry, and staff gating remain unchanged until their purpose, caller chain, and migration contract are reviewed individually.
4. Do not use a blanket host replacement or redirect every legacy API request to the Worker. The Worker does not implement those provider/media contracts.
5. A separate SnapDragon sign-in screen/navigation hook is needed. It must not reuse or modify YouTube login.

## Work performed

- Static inspection only.
- No Smali, manifest, resource, asset, original APK, Worker runtime, D1 schema/data, secrets, endpoint, subscription, or production configuration changed.
- No deployment, APK release, or merge to `main`.

## Required next implementation sequence

1. Finish tracing the exact top-level navigation entry point and the best safe location for a separate SnapDragon account entry.
2. Match the Worker client auth/device routes and payload schemas to a new SnapDragon-only client flow.
3. Specify session/token storage and device identity without touching YouTube account state.
4. Prepare an exact file/method change proposal and protected-feature regression checks.
5. Implement only SnapDragon-owned client paths in a derived copy; preserve third-party services until each migration is individually approved.
