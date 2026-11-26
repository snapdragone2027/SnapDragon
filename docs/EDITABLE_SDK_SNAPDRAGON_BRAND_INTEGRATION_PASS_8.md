# SnapDragon Brand Integration — Pass 8

Branch: `admin/dashboard-update-release`

## Implemented in the editable workspace

The SnapDragon brand is now wired into the Android application identity resources:

1. Added a dedicated vector launcher icon at `res/mipmap/snapdragon_launcher.xml` for API 21+.
2. Added an adaptive launcher icon at `res/mipmap-anydpi-v26/snapdragon_launcher.xml` for Android 8.0+.
3. Added a dedicated dark-blue launcher background color resource.
4. Updated only the `<application>` icon references in `AndroidManifest.xml`:
   - `android:icon` now references `@mipmap/snapdragon_launcher`.
   - `android:roundIcon` now references `@mipmap/snapdragon_launcher`.
5. The separately added SnapDragon name resources remain available. Existing `app_name` is already `Snap Dragon` and was not modified.

## Protected files verified unchanged

SHA-256 comparisons between the prior editable artifact and this integrated workspace confirm no changes to:
- `res/values/strings.xml`
- `res/navigation/setting_tab_navigation.xml`
- `res/xml/snaptube_settings.xml`
- existing drawable resource sample `res/drawable/brand_dot.xml`

No Layout XML, existing Drawables, Strings XML, Preferences XML, Navigation XML, Assets, Native Libraries, DEX, or Smali code was edited. The only existing file changed is the application icon reference in `AndroidManifest.xml`, which is required to make the new launcher icon active.

## Build status

- All new XML files and the modified manifest parse as valid XML.
- The new launcher icon references resolve to newly added resources.
- The editable workspace archive was regenerated as `snapdragon-editable-dex-workspace-brand-integrated.zip`.
- The original APK and original DEX snapshot remain untouched inside the archive.
- A new APK has **not** been rebuilt or installed: Apktool is unavailable in this execution environment. Therefore this pass is source/workspace-integrated, not a tested APK release.

No server, account, download, media extraction, YouTube subscription, ad SDK, package ID, signing key, or production release behavior was changed.
