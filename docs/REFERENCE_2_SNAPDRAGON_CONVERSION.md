# Reference 2 — Convert the original SnapTube APK into SnapDragon

## User-approved scope
Work only on converting the existing original Android APK in this repository into SnapDragon. Do not work on the separate `customer-android` app.

The intended result is the same original app product rebranded and independently connected to SnapDragon-owned services:
- Replace the app identity (display name, launcher branding, visible product naming) with SnapDragon.
- Inventory all SnapTube identity, endpoints, SDK/provider integrations, update/configuration services, analytics, advertising, push, and account-related links found in the APK.
- Replace old service connections with SnapDragon-owned endpoints and equivalent services where technically possible and authorized.
- Remove old SnapTube connections only after a working, tested SnapDragon replacement exists.
- Preserve original app functionality as far as technically possible.
- Produce and test a rebuilt, signed APK before calling the conversion complete.

## Safety and scope boundaries
- Do not modify `main`; work on `admin/dashboard-update-release`.
- Do not delete or overwrite the original split APK parts.
- Do not change signing keys or package identity without assessing update/install consequences and obtaining approval.
- Do not use private SnapTube credentials, private APIs, or accounts without authorization. Reimplement equivalent behavior behind SnapDragon-owned services.
- Do not claim full independence based only on changing the label/icon.
- Do not work on `customer-android` unless separately requested.

## Technical baseline confirmed in repository
- The original APK is stored as `base.apk.part0`, `base.apk.part1`, and `base.apk.part2`.
- `assemble-apk.sh` concatenates the parts and verifies size and SHA-256.
- `patch.sh` currently decodes with `apktool --no-src`, changes a small set of app-name strings/manifest label, and rebuilds an unsigned APK. It does not replace endpoints, SDK integrations, package identity, icons, or app behavior.
- `.github/workflows/build.yml` signs the patched APK if signing secrets are configured.
- The repository does not contain the original Android application source project. The current process is binary APK patching, not a source rebuild.

## Work plan
1. Run a read-only APK inventory: manifest, package ID, permissions, activities/services/receivers/providers, URLs/domains, SDK/provider strings, and resource branding.
2. Classify each finding as confirmed active, present but unconfirmed, or obsolete/unused. A string match alone is not proof of an active connection.
3. Map each confirmed feature to a SnapDragon-owned API/service and identify missing backend functionality.
4. Implement and test SnapDragon service replacements.
5. Patch/rebuild the APK in controlled steps, preserving the original artifact and documenting each change.
6. Verify network destinations, critical app flows, install/signature behavior, and regressions before removing any legacy connection.
7. Release only after all critical checks pass; report any features that cannot be replaced from the binary APK alone.

## Acceptance criteria
- No SnapTube branding remains in user-visible app surfaces that can be modified.
- No confirmed legacy runtime connection remains without an explicit documented reason.
- All replaced features communicate with SnapDragon-owned HTTPS endpoints.
- No server secrets are embedded in the APK.
- Original app core flows still work in tests.
- APK signature/install/update behavior is verified and limitations are documented.
