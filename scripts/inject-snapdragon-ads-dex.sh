#!/usr/bin/env bash
set -euo pipefail

APK="${1:-unsigned_snapdragon.apk}"
ANDROID_HOME="${ANDROID_HOME:-/usr/local/lib/android/sdk}"
ANDROID_JAR="$ANDROID_HOME/platforms/android-35/android.jar"
D8="$ANDROID_HOME/build-tools/35.0.0/d8"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

test -s "$APK" || { echo "Missing APK: $APK" >&2; exit 1; }
test -f "$ANDROID_JAR" || { echo "Missing Android API jar: $ANDROID_JAR" >&2; exit 1; }
test -x "$D8" || { echo "Missing D8 compiler: $D8" >&2; exit 1; }
test -s "ads/SnapDragonAds.java" || { echo "Missing ads/SnapDragonAds.java" >&2; exit 1; }

mkdir -p "$WORK/classes" "$WORK/dex"
javac -source 8 -target 8 -classpath "$ANDROID_JAR" -d "$WORK/classes" ads/SnapDragonAds.java
jar cf "$WORK/snapdragon-ads.jar" -C "$WORK/classes" .
"$D8" --min-api 21 --lib "$ANDROID_JAR" --output "$WORK/dex" "$WORK/snapdragon-ads.jar"
test -s "$WORK/dex/classes.dex"

python3 - "$APK" "$WORK/dex/classes.dex" <<'PY'
from pathlib import Path
from zipfile import ZipFile, ZIP_STORED
import re, sys

apk, dex = map(Path, sys.argv[1:])
with ZipFile(apk, "a") as archive:
    names = set(archive.namelist())
    indexes = [1 if name == "classes.dex" else int(match.group(1))
               for name in names
               if (match := re.fullmatch(r"classes(\\d+)\\.dex", name)) or name == "classes.dex"]
    target = f"classes{max(indexes or [1]) + 1}.dex"
    if target in names:
        raise SystemExit(f"Refusing to overwrite existing DEX entry: {target}")
    archive.write(dex, target, compress_type=ZIP_STORED)
    print(f"Injected SnapDragon Ads layer into {target}")
PY

unzip -t "$APK" >/dev/null
echo "SnapDragon Ads DEX injection verified."
