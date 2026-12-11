#!/usr/bin/env bash
# Identity layer only: package namespace + visible app label.
set -euo pipefail
WORK="$1"
if [[ -z "$WORK" ]]; then WORK="apk_work"; fi
MANIFEST="$WORK/AndroidManifest.xml"
[[ -f "$MANIFEST" ]] || { echo "ERROR: missing $MANIFEST"; exit 1; }

python3 - "$WORK" <<'PY'
import re, sys
from pathlib import Path

root = Path(sys.argv[1])
manifest = root / "AndroidManifest.xml"
source = manifest.read_text(encoding="utf-8")
source = source.replace('package="com.snaptube.premium"', 'package="com.snapdragon.customer"')

# Keep the application label resource-backed so every locale uses app_name.
application = re.search(r'<application\b[^>]*>', source, flags=re.S)
if not application:
    raise SystemExit("ERROR: <application> element not found")
tag = application.group(0)
if re.search(r'android:label="[^"]*"', tag):
    tag = re.sub(r'android:label="[^"]*"', 'android:label="@string/app_name"', tag, count=1)
else:
    tag = tag[:-1] + ' android:label="@string/app_name">'
source = source[:application.start()] + tag + source[application.end():]

# The launcher entry in this base is an activity-alias (MainExploreAlias).
# Normalize labels on every MAIN + LAUNCHER activity/activity-alias to app_name.
element_pattern = re.compile(r'<(activity|activity-alias)\b[^>]*>.*?</\1>', re.S)
launcher_count = 0
def normalize_launcher(match):
    global launcher_count
    block = match.group(0)
    if 'android.intent.action.MAIN' not in block or 'android.intent.category.LAUNCHER' not in block:
        return block
    launcher_count += 1
    opening_end = block.find('>')
    opening = block[:opening_end + 1]
    if re.search(r'android:label="[^"]*"', opening):
        opening = re.sub(r'android:label="[^"]*"', 'android:label="@string/app_name"', opening, count=1)
    else:
        opening = opening[:-1] + ' android:label="@string/app_name">'
    return opening + block[opening_end + 1:]

source = element_pattern.sub(normalize_launcher, source)
if launcher_count == 0:
    raise SystemExit("ERROR: no MAIN + LAUNCHER activity/activity-alias found")
manifest.write_text(source, encoding="utf-8")
print(f"Normalized application label and {launcher_count} launcher component(s) to @string/app_name.")

# Update every app_name definition in every locale-specific values directory.
resource_files = sorted((root / "res").glob("values*/strings.xml"))
if not resource_files:
    raise SystemExit("ERROR: no res/values*/strings.xml files found after APK decode")
definition = re.compile(r'(<string\b(?=[^>]*\bname=["\']app_name["\'])[^>]*>).*?(</string>)', re.S)
updated = 0
for path in resource_files:
    text = path.read_text(encoding="utf-8")
    text, count = definition.subn(lambda m: m.group(1) + "SnapDragon" + m.group(2), text)
    if count:
        path.write_text(text, encoding="utf-8")
        updated += count
        print(f"Updated {count} app_name definition(s): {path}")
if updated == 0:
    raise SystemExit("ERROR: app_name was not found in any res/values*/strings.xml")
print(f"Updated app_name in {updated} definition(s) across {len(resource_files)} locale resource file(s).")
PY

# Rewrite all textual package references in Smali/XML.
while IFS= read -r -d '' file; do
  sed -i \
    -e 's/com\.snaptube\.premium/com.snapdragon.customer/g' \
    -e 's#com/snaptube/premium#com/snapdragon/customer#g' "$file"
done < <(find "$WORK" -type f \( -name '*.smali' -o -name '*.xml' \) -print0)

# Move package source directories to match the new descriptor path.
while IFS= read -r -d '' olddir; do
  parent="$(dirname "$(dirname "$(dirname "$olddir")")")"
  target="$parent/com/snapdragon/customer"
  mkdir -p "$target"
  if [[ -d "$olddir" ]]; then
    cp -a "$olddir/." "$target/"
    rm -rf "$olddir"
  fi
done < <(find "$WORK" -type d -path '*/com/snaptube/premium' -print0)

# Remove now-empty legacy package directories.
find "$WORK" -type d -empty -path '*/com/snaptube*' -delete || true

echo "Identity patch applied: com.snapdragon.customer / SnapDragon"
