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

test -f "$APK" || { echo "Missing APK: $APK" >&2; exit 1; }
test -f "$ANDROID_JAR" || { echo "Missing Android API jar: $ANDROID_JAR" >&2; exit 1; }
test -x "$D8" || { echo "Missing D8 compiler: $D8" >&2; exit 1; }
mkdir -p "$WORK/classes" "$WORK/dex"
javac -source 8 -target 8 -classpath "$ANDROID_JAR" -d "$WORK/classes" updater/GitHubUpdater.java
jar cf "$WORK/updater.jar" -C "$WORK/classes" .
"$D8" --min-api 21 --lib "$ANDROID_JAR" --output "$WORK/dex" "$WORK/updater.jar"
test -s "$WORK/dex/classes.dex"

python3 - "$APK" "$WORK/dex/classes.dex" <<'PY'
from pathlib import Path
from zipfile import ZipFile, ZIP_STORED
import re, sys
apk, dex = map(Path, sys.argv[1:])
with ZipFile(apk, "a") as z:
    names = set(z.namelist())
    indexes = [1 if n == "classes.dex" else int(m.group(1))
               for n in names if (m := re.fullmatch(r"classes(\d+)\.dex", n)) or n == "classes.dex"]
    target = f"classes{max(indexes or [1]) + 1}.dex"
    if target in names:
        raise SystemExit(f"Refusing to overwrite existing dex: {target}")
    z.write(dex, target, compress_type=ZIP_STORED)
    print(f"Injected GitHubUpdater into {target}")
PY
unzip -t "$APK" >/dev/null
echo "GitHub updater DEX injection verified."
