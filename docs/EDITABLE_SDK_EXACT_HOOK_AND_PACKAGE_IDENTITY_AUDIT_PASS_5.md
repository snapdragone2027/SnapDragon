# Editable SDK — Exact Hook and Package Identity Audit, Pass 5

Date: 2026-11-26
Branch: `admin/dashboard-update-release`

## Confirmed from the immutable editable artifact

Artifact: `snapdragon-editable-dex-workspace` (GitHub Actions run 45842203779)
Original assembled APK SHA-256:
`006e19f4362a488a801ae782548bcb3716da37ca644c3e218764a90a59bad251`

### Package identity

- `AndroidManifest.xml` package: `com.snaptube.premium`
- `apktool.yml` versionCode: `76571501`
- `apktool.yml` versionName: `7.65.1.76571501`
- Worker feed/release lookup key observed in server code: `com.snapdragon.client`

These package identifiers do not match. The SDK package identity must remain `com.snaptube.premium`. Do not rename the app package to satisfy the Worker lookup. Before enabling release metadata in the app, the server's lookup contract needs a reviewed additive compatibility mapping for the actual package ID, or the client must omit that optional release lookup. This must not trigger a production deployment or server data change in this pass.

### Exact preference callback

File:
`smali_classes4/com/snaptube/premium/settings/SettingsPreferenceFragment.smali`

- `r2(Landroidx/preference/Preference;)Z` is the preference click dispatcher.
- It reads the clicked preference key and switches on known keys.
- The `setting_account` branch checks the existing YouTube account state through `Lo/yy4;->d()Z`.
- When signed in, it navigates to `/setting_account_profile`.
- That destination is `MeYouTubeLibraryFragment` in `res/navigation/setting_tab_navigation.xml`.
- When not signed in, the existing YouTube login path is invoked.
- `E3()V` separately updates the existing account preference state/visibility.

The additive hook should therefore be a new independent key branch in `r2`, plus a new preference resource and dedicated destination/screen. It must not alter the existing `setting_account` branch, `E3()`, YouTube ViewModel, or YouTube navigation destination.

### Exact resource placement

`res/xml/snaptube_settings.xml` contains the existing `setting_account` row under the information category. Add a separate `snapdragon_account` row adjacent to it, with its own title and icon resources. Do not reuse `ic_account` or `title_account` if that would make the two account types indistinguishable.

`res/navigation/setting_tab_navigation.xml` currently registers `setting_account_profile` as `MeYouTubeLibraryFragment`. The new SnapDragon destination must have a unique ID and a SnapDragon-owned class.

## Implementation boundary

This pass is inspection/documentation only. No APK runtime files, Worker routes, D1 records, secrets, production deployments, package identity, signing configuration, or release artifacts were changed.

The next implementation work must happen only in a derived copy of the editable artifact. Keep the original APK and original DEX immutable. Continue to protect all existing provider/media/extractor, subscription, ad, push, update, telemetry, and YouTube functionality.

## Remaining gates before coding the screen

1. Confirm the exact Worker CORS/auth error response behavior and route method/body contracts from the Worker source.
2. Select a supported Android implementation path consistent with dependencies already packaged in this APK; do not assume AndroidX components are available without inspecting dependencies.
3. Implement isolated email-code login, bearer token storage backed by Android Keystore, and per-install random device key storage.
4. Keep device registration separate from user credentials; never collect hardware identifiers.
5. Verify package compatibility for optional release metadata without changing `com.snaptube.premium`.
6. Build and run static checks; report signing and on-device runtime tests separately if unavailable.
