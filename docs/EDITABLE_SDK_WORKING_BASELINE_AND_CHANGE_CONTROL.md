# SnapDragon Editable SDK — Approved Working Baseline and Change-Control Rules

Date: 2026-11-26  
Repository: `xo6000/SnapDragon`  
Working branch: `admin/dashboard-update-release`

## 1. Active working copy

The active editable working copy is the decoded APK/SDK workspace generated from the original split APK parts in the repository:

- GitHub Actions workflow: [Reference 2 — Editable DEX Workspace and Static Verification](https://github.com/xo6000/SnapDragon/actions/runs/45842203779)
- Artifact: `snapdragon-editable-dex-workspace`
- Artifact ID: `15129246745`
- Artifact SHA-256: `3f2daf33b116b1d0bf926fb040230f0ba1f45a7ca02b12803b6adf640d6f45bc`
- Original assembled APK SHA-256: `006e19f4362a488a801ae782548bcb3716da37ca644c3e218764a90a59bad251`
- Original DEX entries preserved: 6
- Editable Smali files: 49,434
- Apktool: 3.0.3
- Full decoded tree: `reference2-dex-artifacts/editable/`
- Immutable original APK: `reference2-dex-artifacts/original/base.apk`
- Immutable original DEX files: `reference2-dex-artifacts/original/dex/`

The original APK was assembled from the three repository parts `base.apk.part0`, `base.apk.part1`, and `base.apk.part2`. The extraction and unsigned round-trip rebuild succeeded. The verification confirmed matching package/version/SDK declarations/permissions, six matching DEX entry names, and valid ZIP integrity for both APKs. This is a static packaging check, not a signed release or runtime test.

**This decoded artifact is the active editable copy.** The separate `customer-android/` directory is a small native Compose client shell and is not a substitute for this original-APK-derived editable SDK workspace. Do not switch the work to that shell.

The artifact is retained by GitHub Actions until 2026-12-26. Keep the artifact ID and digest as the immutable baseline reference. Do not overwrite or delete the original split APK parts or the baseline artifact.

## 2. Protected behavior — no changes without explicit approval

The following are frozen. Do not edit, replace, disable, migrate, rename, or alter their configuration, request data, endpoints, response parsing, subscriptions, or behavior without first presenting the exact proposed change and receiving explicit approval:

1. Video/audio download behavior, download metadata, formats, qualities, and download destinations.
2. Music discovery, music extraction, music downloads, playlists, and related data.
3. TikTok integration, TikTok subscriptions/following-related behavior, and TikTok-specific services/configuration.
4. YouTube, search, extraction, public-site integrations, and all other existing media-provider flows.
5. Any developer-owned or third-party linked service, account, project, app ID, key, endpoint, subscription, SDK, or monetization configuration.
6. Existing provider-specific ad/mediation integrations and their IDs/configuration, until the owner, purpose, and impact have been reviewed with the user.

A string match, apparent legacy hostname, unused-looking SDK, or static call candidate is not permission to change it.

## 3. Work allowed without changing protected behavior

- Inspect the editable copy and map SnapDragon-specific identity, admin/control-plane, account/device, and platform-management integrations.
- Compare those paths with the SnapDragon-owned Cloudflare Worker and D1 contracts.
- Identify developer/vendor dependencies, ownership gaps, data flows, and credentials/configuration locations without exposing secret values.
- Prepare a change proposal that states exact file/class/method, old behavior, proposed behavior, server contract, protected-feature impact, rollback, and tests.
- Add audit documentation and static tests that do not alter APK runtime behavior.

## 4. Approval gate

Before any runtime change touching a developer/vendor-linked integration or a protected feature, report:

- exact Smali path and method(s);
- caller chain and evidence that the code is active;
- current host/path/configuration and what owns it;
- exact SnapDragon replacement contract, if any;
- expected impact on downloads, music, TikTok, subscriptions, ads, and other integrations;
- required server/database/configuration changes;
- test and rollback plan.

Wait for the user's explicit approval before implementing that change. Do not infer approval from a general instruction to continue the project.

## 5. Server integration order

1. Trace the editable SDK's SnapDragon-specific control-plane call sites only.
2. Map each request and response to the current Worker routes and D1 schema.
3. Identify missing routes, ownership dependencies, and any data-model mismatch.
4. Present the proposed integration and any developer-linked changes for review.
5. Implement only approved changes in a derived working copy, never in the immutable original.
6. Build, compare protected-feature call-site fingerprints, run contract tests, and report what has and has not been runtime-tested.
7. Do not publish or deploy until explicitly approved.

## 6. Current verified baseline result

The latest workflow run `45842203779` completed successfully. It produced the immutable original, decoded editable tree, rebuilt unsigned APK, and static route inventory. No app behavior, service endpoint, branding, or DEX instruction was changed during extraction. Static inventory contains 49,434 Smali files, 8,221 distinct host-like references, 1,263 distinct path values, 303 literal host/path pairs, 2,699 narrow network-call candidates, and 818 manifest integration points. These are candidates, not proof of live traffic.

## 7. Non-goals

- Do not treat `customer-android/` as the original-APK-derived SDK.
- Do not edit the original APK or original split parts.
- Do not silently remove third-party SDKs or developer-owned services.
- Do not alter protected download/music/TikTok/subscription behavior.
- Do not deploy or change production data during static audit.
- Do not merge this branch into `main` without explicit approval.
