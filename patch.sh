#!/usr/bin/env bash
set -euo pipefail
APK="${APK_PATH:-base.apk}"
WORK_DIR="apk_work"
OUT_APK="unsigned_snapdragon.apk"
NEW_NAME="سناب دراغون"

test -f "$APK" || { echo "Missing APK: $APK"; exit 1; }
rm -rf "$WORK_DIR"
apktool d "$APK" -o "$WORK_DIR" -f

PATCH_FILE="${PATCH_FILE:-SNAPDRAGON_AD_REMOVAL_INTEGRATED.patch}"
test -f "$PATCH_FILE" || { echo "Missing integrated ad-removal patch: $PATCH_FILE" >&2; exit 1; }

# Validate every Smali hunk before changing the decoded APK.
patch --dry-run --batch --forward --fuzz=3 -p1 -d "$WORK_DIR" < "$PATCH_FILE"
patch --batch --forward --fuzz=3 -p1 -d "$WORK_DIR" < "$PATCH_FILE"
echo "Integrated SnapDragon ad-removal patch applied."

UPDATE_BUTTON_PATCH="${UPDATE_BUTTON_PATCH:-SNAPDRAGON_INTERNAL_UPDATE_BUTTON.patch}"
test -f "$UPDATE_BUTTON_PATCH" || { echo "Missing internal update button patch: $UPDATE_BUTTON_PATCH" >&2; exit 1; }
patch --dry-run --batch --forward --fuzz=3 -p1 -d "$WORK_DIR" < "$UPDATE_BUTTON_PATCH"
patch --batch --forward --fuzz=3 -p1 -d "$WORK_DIR" < "$UPDATE_BUTTON_PATCH"
echo "Internal update button patch applied."

UPDATE_SERVICE_PATCH="${UPDATE_SERVICE_PATCH:-SNAPDRAGON_INTERNAL_UPDATE_SERVICE.patch}"
test -f "$UPDATE_SERVICE_PATCH" || { echo "Missing SnapDragon update service patch: $UPDATE_SERVICE_PATCH" >&2; exit 1; }
patch --dry-run --batch --forward --fuzz=3 -p1 -d "$WORK_DIR" < "$UPDATE_SERVICE_PATCH"
patch --batch --forward --fuzz=3 -p1 -d "$WORK_DIR" < "$UPDATE_SERVICE_PATCH"
echo "SnapDragon-owned update service patch applied."

python3 - "$WORK_DIR" "$NEW_NAME" "${APP_VERSION_NAME:-}" "${APP_VERSION_CODE:-}" <<'PY'
import pathlib, re, sys
root = pathlib.Path(sys.argv[1])
label = sys.argv[2]
version_name = sys.argv[3]
version_code = sys.argv[4]
for p in root.glob("res/**/strings.xml"):
    s = p.read_text(encoding="utf-8")
    for key in ("app_name", "appName", "application_name", "launcher_name", "app_label"):
        s = re.sub(r'(<string name="' + re.escape(key) + r'"[^>]*>)[^<]*(</string>)',
                   lambda m: m.group(1) + label + m.group(2), s)
    p.write_text(s, encoding="utf-8")
manifest = root / "AndroidManifest.xml"
s = manifest.read_text(encoding="utf-8")
s = re.sub(r'(android:label=")(?!@string/)[^"]*(")',
           lambda m: m.group(1) + label + m.group(2), s)
if version_name and version_code:
    if 'android:versionCode="' in s:
        s = re.sub(r'android:versionCode="[^"]*"', f'android:versionCode="{version_code}"', s, count=1)
    else:
        s = s.replace(' package="com.snaptube.premium"', f' android:versionCode="{version_code}" package="com.snaptube.premium"', 1)
    if 'android:versionName="' in s:
        s = re.sub(r'android:versionName="[^"]*"', f'android:versionName="{version_name}"', s, count=1)
    else:
        s = s.replace(f'android:versionCode="{version_code}"', f'android:versionCode="{version_code}" android:versionName="{version_name}"', 1)
manifest.write_text(s, encoding="utf-8")
PY

apktool b "$WORK_DIR" -o "$OUT_APK"
echo "Built $OUT_APK"
