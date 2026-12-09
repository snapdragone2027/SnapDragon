#!/usr/bin/env bash
# Identity layer only: package namespace + visible app label.
set -euo pipefail
WORK="${1:-apk_work}"
MANIFEST="$WORK/AndroidManifest.xml"
[[ -f "$MANIFEST" ]] || { echo "ERROR: missing $MANIFEST"; exit 1; }

python3 - "$MANIFEST" <<'PY'
import re, sys
from pathlib import Path
p = Path(sys.argv[1])
s = p.read_text(encoding="utf-8")
s = s.replace('package="com.snaptube.premium"', 'package="com.snapdragon.customer"')
# Force the application label without touching unrelated component labels.
m = re.search(r'<application\b[^>]*>', s, flags=re.S)
if not m:
    raise SystemExit("ERROR: <application> element not found")
tag = m.group(0)
if re.search(r'android:label="[^"]*"', tag):
    tag = re.sub(r'android:label="[^"]*"', 'android:label="SnapDragon"', tag, count=1)
else:
    tag = tag[:-1] + ' android:label="SnapDragon">'
s = s[:m.start()] + tag + s[m.end():]
p.write_text(s, encoding="utf-8")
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
