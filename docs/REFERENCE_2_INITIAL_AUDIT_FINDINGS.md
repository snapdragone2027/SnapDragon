# Reference 2 — Initial APK audit findings

Audit run: https://github.com/xo6000/SnapDragon/actions/runs/45749131458
Branch: `admin/dashboard-update-release`
Artifact: `reference2-original-apk-audit`

## Confirmed package facts
- Package: `com.snaptube.premium`
- Version: `7.65.1.76571501`
- min SDK: 21
- target SDK: 35
- Original APK was assembled from the repository's three preserved parts and decoded successfully.

## Manifest evidence
The manifest contains SnapTube-specific components and behaviors, including:
- `SnapTubeOnlineConfigScheduleReceiver`
- `CheckSelfUpgradeReceiver` and self-upgrade intent filters
- `FcmService` with Firebase Messaging event handling
- SnapTube content/export providers and authorities under `com.snaptube.premium`
- Deep-link and web intent filters including `www.snaptubeapp.com`

These are strong integration indicators, but a manifest declaration alone does not prove a component is active in every app session.

## Endpoint and SDK candidates found in APK strings/resources
- `snaptube-eb104.firebaseio.com`
- `staging.api.snaptube.app`
- `staging.push.snaptube.app`
- `www.snaptubeapp.com`
- `misc.api.thejeu.com`
- `img-app.thejeu.com`
- `api.snapcleanerapp.com`
- Third-party ad/measurement SDK endpoints including InMobi, Pangle, and SensorsData-related assets.

Important: static string presence does not prove runtime use. The audit output includes many unrelated library and sample URLs. Each candidate must be traced to code paths and runtime traffic before removal.

## Permissions observed
The app requests broad functionality including package install/delete, storage/media, usage stats, overlay, foreground services, notifications, installed-app queries, network, and Google advertising ID. Do not remove permissions blindly; map each permission to the app feature and verify whether it is still required.

## Current limitations
- No original Android source project is present; this is a binary APK.
- The current patch process uses apktool without source decompilation and is not sufficient to replace embedded service behavior.
- The current audit is static only; it does not establish runtime endpoint usage.
- The existing APK's package ID and signing identity must be assessed before changing them because that affects installation and update compatibility.

## Next technical tasks
1. Decompile DEX code for endpoint call sites and feature ownership.
2. Separate SnapTube-owned endpoints from unrelated provider, content, and third-party SDK endpoints.
3. Inspect app config, Firebase configuration, online config, self-upgrade, push, analytics, and advertising integrations.
4. Map each required feature to a SnapDragon API before patching.
5. Use controlled runtime testing to confirm traffic and behavior.
6. Keep all original APK parts unchanged and do not remove a connection until its replacement is tested.
