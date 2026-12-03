#!/usr/bin/env bash
set -euo pipefail

APK="${1:-unsigned_snapdragon.apk}"
ANDROID_HOME="${ANDROID_HOME:-${ANDROID_SDK_ROOT:-$HOME/android-sdk}}"
ANDROID_SDK_ROOT="${ANDROID_SDK_ROOT:-$ANDROID_HOME}"
ANDROID_PLATFORM="${ANDROID_PLATFORM:-android-35}"
ANDROID_JAR="${ANDROID_JAR:-$ANDROID_HOME/platforms/$ANDROID_PLATFORM/android.jar}"
if [[ -z "${D8:-}" ]]; then
  if [[ -n "${ANDROID_BUILD_TOOLS_VERSION:-}" ]]; then
    D8="$ANDROID_HOME/build-tools/$ANDROID_BUILD_TOOLS_VERSION/d8"
  else
    D8="$(find "$ANDROID_HOME/build-tools" -type f -name d8 2>/dev/null | sort -V | tail -n 1)"
  fi
fi

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

test -s "$APK" || { echo "Missing APK: $APK" >&2; exit 1; }
test -f "$ANDROID_JAR" || { echo "Missing Android API jar: $ANDROID_JAR" >&2; exit 1; }
test -x "$D8" || { echo "Missing D8 compiler: $D8" >&2; exit 1; }
test -s "extractor/RailwayVideoExtractor.java" || { echo "Missing extractor/RailwayVideoExtractor.java" >&2; exit 1; }

mkdir -p "$WORK/classes" "$WORK/dex"
javac -source 8 -target 8 -classpath "$ANDROID_JAR" -d "$WORK/classes" extractor/RailwayVideoExtractor.java
jar cf "$WORK/railway-extractor.jar" -C "$WORK/classes" .
"$D8" --min-api 21 --lib "$ANDROID_JAR" --output "$WORK/dex" "$WORK/railway-extractor.jar"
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
               if (match := re.fullmatch(r"classes(\d+)\.dex", name)) or name == "classes.dex"]
    target = f"classes{max(indexes or [1]) + 1}.dex"
    if target in names:
        raise SystemExit(f"Refusing to overwrite existing DEX entry: {target}")
    archive.write(dex, target, compress_type=ZIP_STORED)
    print(f"Injected SnapDragon Railway extractor into {target}")
PY

unzip -t "$APK" >/dev/null
echo "SnapDragon Railway extractor DEX injection verified."
