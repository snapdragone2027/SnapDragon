#!/usr/bin/env bash
set -euo pipefail
umask 077

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

: "${SNAPDRAGON_KEYSTORE_PATH:?Set SNAPDRAGON_KEYSTORE_PATH to a local keystore file}"
: "${SNAPDRAGON_KEYSTORE_PASSWORD:?Set SNAPDRAGON_KEYSTORE_PASSWORD in the local shell environment}"
: "${SNAPDRAGON_KEY_ALIAS:?Set SNAPDRAGON_KEY_ALIAS in the local shell environment}"
test -f "$SNAPDRAGON_KEYSTORE_PATH" || {
  echo "Keystore file not found: $SNAPDRAGON_KEYSTORE_PATH" >&2
  exit 1
}
if [[ -z "${SNAPDRAGON_KEY_PASSWORD:-}" ]]; then
  export SNAPDRAGON_KEY_PASSWORD="$SNAPDRAGON_KEYSTORE_PASSWORD"
fi

if [[ -z "${ANDROID_HOME:-}" && -n "${ANDROID_SDK_ROOT:-}" ]]; then
  ANDROID_HOME="$ANDROID_SDK_ROOT"
fi
if [[ -z "${ANDROID_HOME:-}" && -n "${PREFIX:-}" ]]; then
  ANDROID_HOME="$PREFIX/opt/android-sdk"
fi
ANDROID_HOME="${ANDROID_HOME:-$HOME/android-sdk}"
ANDROID_SDK_ROOT="${ANDROID_SDK_ROOT:-$ANDROID_HOME}"
export ANDROID_HOME ANDROID_SDK_ROOT

for command_name in java patch python3 javac jar unzip sha256sum sed find sort; do
  command -v "$command_name" >/dev/null 2>&1 || {
    echo "Required command not found: $command_name" >&2
    exit 1
  }
done

if [[ -n "${APKTOOL_JAR:-}" ]]; then
  test -f "$APKTOOL_JAR" || { echo "APKTOOL_JAR not found: $APKTOOL_JAR" >&2; exit 1; }
else
  command -v apktool >/dev/null 2>&1 || {
    echo "apktool not found. Install Termux apktool or set APKTOOL_JAR." >&2
    exit 1
  }
fi

BUILD_TOOLS_ROOT="$ANDROID_HOME/build-tools"
if [[ -z "${ANDROID_BUILD_TOOLS_VERSION:-}" ]]; then
  ANDROID_BUILD_TOOLS_VERSION="$(find "$BUILD_TOOLS_ROOT" -mindepth 1 -maxdepth 1 -type d 2>/dev/null | sed 's#.*/##' | sort -V | tail -n 1)"
fi
: "${ANDROID_BUILD_TOOLS_VERSION:?No Android Build-Tools version found under $BUILD_TOOLS_ROOT}"
BUILD_TOOLS="$BUILD_TOOLS_ROOT/$ANDROID_BUILD_TOOLS_VERSION"

if [[ -z "${ANDROID_JAR:-}" ]]; then
  if [[ -f "$ANDROID_HOME/platforms/android-35/android.jar" ]]; then
    ANDROID_JAR="$ANDROID_HOME/platforms/android-35/android.jar"
  else
    ANDROID_JAR="$(find "$ANDROID_HOME/platforms" -type f -name android.jar 2>/dev/null | sort -V | tail -n 1)"
  fi
fi
: "${ANDROID_JAR:?No Android platform android.jar found; set ANDROID_JAR}"

# On Termux, require native alignment/signing tools instead of falling back to host SDK ELF binaries.
if [[ -n "${PREFIX:-}" ]]; then
  command -v zipalign >/dev/null 2>&1 || {
    echo "Termux zipalign is missing. Install it with: pkg install zipalign" >&2
    exit 1
  }
  command -v apksigner >/dev/null 2>&1 || {
    echo "Termux apksigner is missing. Install it with: pkg install apksigner" >&2
    exit 1
  }
fi
# Prefer Termux-native tools from PATH; SDK ELF binaries may not run on Android's bionic libc.
D8="${D8:-$(command -v d8 2>/dev/null || true)}"
ZIPALIGN="${ZIPALIGN:-$(command -v zipalign 2>/dev/null || true)}"
APKSIGNER="${APKSIGNER:-$(command -v apksigner 2>/dev/null || true)}"
D8="${D8:-$BUILD_TOOLS/d8}"
ZIPALIGN="${ZIPALIGN:-$BUILD_TOOLS/zipalign}"
APKSIGNER="${APKSIGNER:-$BUILD_TOOLS/apksigner}"
for tool_path in "$ANDROID_JAR" "$D8" "$ZIPALIGN" "$APKSIGNER"; do
  test -f "$tool_path" || {
    echo "Android SDK tool/file not found: $tool_path" >&2
    exit 1
  }
done
test -x "$D8" || { echo "D8 is not executable: $D8" >&2; exit 1; }
test -x "$ZIPALIGN" || { echo "zipalign is not executable: $ZIPALIGN" >&2; exit 1; }
test -x "$APKSIGNER" || { echo "apksigner is not executable: $APKSIGNER" >&2; exit 1; }

SNAPDRAGON_AAPT2="${SNAPDRAGON_AAPT2:-$(command -v aapt2 2>/dev/null || true)}"
if [[ -n "${PREFIX:-}" && -z "$SNAPDRAGON_AAPT2" ]]; then
  echo "Termux native aapt2 not found. Install it with: pkg install aapt2" >&2
  exit 1
fi
if [[ -n "$SNAPDRAGON_AAPT2" ]]; then
  test -x "$SNAPDRAGON_AAPT2" || { echo "AAPT2 is not executable: $SNAPDRAGON_AAPT2" >&2; exit 1; }
  export SNAPDRAGON_AAPT2
fi

export ANDROID_BUILD_TOOLS_VERSION ANDROID_JAR D8 ZIPALIGN APKSIGNER APKTOOL_JAR
certificate_sha256() {
  local apk="$1"
  local report digest
  report="$("$APKSIGNER" verify --print-certs "$apk" 2>&1)" || {
    printf '%s\n' "$report" >&2
    echo "Could not verify APK signer certificate: $apk" >&2
    return 1
  }
  digest="$(printf '%s\n' "$report" | sed -n 's/.*certificate SHA-256 digest: *//p' | head -n 1)"
  if [[ -z "$digest" ]]; then
    printf '%s\n' "$report" >&2
    echo "SHA-256 signer certificate digest not found: $apk" >&2
    return 1
  fi
  printf '%s' "$digest"
}

echo "[1/6] Assemble and verify the original APK"
bash assemble-apk.sh
ORIGINAL_CERT_SHA256="$(certificate_sha256 base.apk)"
echo "Original APK certificate SHA-256: $ORIGINAL_CERT_SHA256"

echo "[2/6] Decode, patch, build, and inject first-party DEX files"
APK_PATH=base.apk bash patch.sh
UNSIGNED_APK="$ROOT/unsigned_snapdragon.apk"
test -s "$UNSIGNED_APK" || {
  echo "Unsigned APK was not produced: $UNSIGNED_APK" >&2
  exit 1
}

echo "[3/6] Align the unsigned APK"
ALIGNED_APK="$ROOT/SnapDragon-aligned.apk"
"$ZIPALIGN" -f -p 4 "$UNSIGNED_APK" "$ALIGNED_APK"
"$ZIPALIGN" -c -v 4 "$ALIGNED_APK"

echo "[4/6] Sign with the local keystore (credentials are read from environment only)"
SIGNED_APK="$ROOT/SnapDragon-signed.apk"
"$APKSIGNER" sign \
  --ks "$SNAPDRAGON_KEYSTORE_PATH" \
  --ks-key-alias "$SNAPDRAGON_KEY_ALIAS" \
  --ks-pass env:SNAPDRAGON_KEYSTORE_PASSWORD \
  --key-pass env:SNAPDRAGON_KEY_PASSWORD \
  --out "$SIGNED_APK" \
  "$ALIGNED_APK"

echo "[5/6] Verify the signed APK"
"$APKSIGNER" verify --verbose --print-certs "$SIGNED_APK"
NEW_CERT_SHA256="$(certificate_sha256 "$SIGNED_APK")"

echo "[6/6] Certificate comparison"
echo "Original APK certificate SHA-256: $ORIGINAL_CERT_SHA256"
echo "New APK certificate SHA-256:      $NEW_CERT_SHA256"
if [[ "$ORIGINAL_CERT_SHA256" == "$NEW_CERT_SHA256" ]]; then
  echo "Certificate result: MATCH"
else
  echo "Certificate result: DIFFERENT (Android will not treat this as an in-place update signed by the same key)."
fi
echo "Signed APK created locally: $SIGNED_APK"
