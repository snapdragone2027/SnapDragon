# Editable SDK — SnapDragon Brand Resources and Asset Inventory (Pass 7)

Branch: `admin/dashboard-update-release`

## Approved scope applied

Added two **new, additive** Android resources under `sdk-overlays/snapdragon-brand/res/`:

- `drawable-nodpi/snapdragon_brand_logo.xml`: standalone blue/silver cyber-dragon vector logo.
- `values/snapdragon_brand.xml`: new `snapdragon_brand_name` and `snapdragon_brand_short_name` string resources.

The same two resources were added to the extracted editable workspace. No existing resource file was replaced.

## Explicitly preserved

No edits were made to:
- `AndroidManifest.xml`
- existing `res/values/strings.xml`
- existing Drawables (the logo is a new file; no existing drawable was changed)
- Layout XML
- Preferences XML
- Navigation XML
- Native libraries
- existing Assets
- DEX or Smali application logic

The existing `app_name` string already reads `Snap Dragon`; it was not changed. The new SnapDragon strings are separate resources and do not automatically change the launcher label or screens until a future, separately approved integration references them.

## Assets inventory observed in the editable SDK

Top-level files and folders observed:
- `ad_block_host`: host/domain data used by ad-blocking or filtering logic; preserve.
- `ads_guide.json`: advertising guide/configuration data; preserve.
- `*.lottie`, `lottie_restore_success.json`: Lottie animation assets used by UI states and guides; preserve.
- `country_languages.json`, `languages.json`, `lang.st`, `dic`: language, locale, and text/dictionary data; preserve.
- `full_sites.json`: website/catalog data used by site-related features; preserve.
- `*_tab_response_search`: prebuilt response/search data for named site integrations; preserve.
- `pic_email.json`: email illustration/vector animation data; preserve.
- `rv_binddatas.xml`: binding/configuration data; preserve.
- `js/loader.js`: JavaScript loader used by a web/JS feature; preserve.
- `youtube/getpo_precoded`: YouTube-related precomputed data; preserve.
- `tt_mime_type.pro`: ProGuard/R8-related configuration data; preserve.
- `channel.mf`: channel/metadata marker; preserve.
- `dexopt/baseline.prof` and `baseline.profm`: runtime profile optimization metadata; preserve.

These descriptions are based on filenames, formats, and static placement. Exact runtime consumers for every file have not all been traced. No asset was changed.

## Validation and limitations

- Both newly added XML resources parse successfully as XML.
- Hashes of the protected existing manifest, strings, settings preferences, and navigation file were checked after the workspace edit; those files remain unchanged.
- The editable workspace was repackaged as `snapdragon-editable-dex-workspace-brand-pass7.zip`.
- Apktool is not installed in the current execution environment, so a fresh APK rebuild/Android runtime test has **not** been performed.
- This is an additive brand-resource preparation only. No app screen, launcher icon, login, server endpoint, APK signature, or release behavior has been changed.
