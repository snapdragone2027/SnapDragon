#!/usr/bin/env bash
set -euo pipefail
umask 077

# SnapDragon TEST APK: this is signed with a newly generated local test key.
# Its certificate will differ from the original app, so it CANNOT update/install
# over the existing SnapDragon APK. No APK is built until this script is run.

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"
CHECK_ONLY=false
if [[ "${1:-}" == "--check-only" ]]; then CHECK_ONLY=true; fi

if [[ -z "${PREFIX:-}" || ! -x "${PREFIX}/bin/pkg" ]]; then
  echo "This script is intended for Termux on Android." >&2
  exit 1
fi

echo "SnapDragon TEST BUILD — the new APK will NOT install over the existing signed app."

# Install native Termux tools. The aapt package supplies native zipalign;
# aapt2, d8, and apksigner are the Termux-native wrappers/packages.
pkg update -y
pkg install -y openjdk-21 python curl unzip patch coreutils aapt aapt2 d8 apksigner

export JAVA_HOME="${JAVA_HOME:-$PREFIX/lib/jvm/java-21-openjdk}"
if [[ -d "$JAVA_HOME" ]]; then export PATH="$JAVA_HOME/bin:$PATH"; fi
export ANDROID_HOME="${ANDROID_HOME:-$PREFIX/opt/android-sdk}"
export ANDROID_SDK_ROOT="$ANDROID_HOME"
mkdir -p "$ANDROID_HOME"

for command_name in java javac keytool python3 curl unzip sha256sum od tr sed awk grep head patch aapt2 zipalign apksigner d8; do
  command -v "$command_name" >/dev/null 2>&1 || {
    echo "Required Termux command is missing after package installation: $command_name" >&2
    exit 1
  }
done

# Install the official Apktool 3.0.3 executable JAR and verify its published SHA-256.
TOOL_DIR="$HOME/.cache/snapdragon-build-tools"
mkdir -p "$TOOL_DIR"
APKTOOL_JAR="$TOOL_DIR/apktool_3.0.3.jar"
APKTOOL_SHA256="dbf930b076c6b9be08d57c449cacefc3bdd6b71ebd59b3066fc0e1f5b14f9423"
if [[ ! -s "$APKTOOL_JAR" ]] || [[ "$(sha256sum "$APKTOOL_JAR" | awk '{print $1}')" != "$APKTOOL_SHA256" ]]; then
  curl -fL --retry 3 \
    "https://github.com/iBotPeaches/Apktool/releases/download/v3.0.3/apktool_3.0.3.jar" \
    -o "$APKTOOL_JAR"
fi
echo "$APKTOOL_SHA256  $APKTOOL_JAR" | sha256sum -c -

# Install Google's Android SDK command-line tools only when sdkmanager is absent.
SDKMANAGER="$ANDROID_HOME/cmdline-tools/latest/bin/sdkmanager"
if [[ ! -x "$SDKMANAGER" ]]; then
  SDK_TMP="$(mktemp -d)"
  trap 'rm -rf "$SDK_TMP"' EXIT
  SDK_ZIP="$SDK_TMP/commandlinetools.zip"
  SDK_URL="https://dl.google.com/android/repository/commandlinetools-linux-9123335_latest.zip"
  SDK_SHA256="0bebf59339eaa534f4217f8aa0972d14dc49e7207be225511073c661ae01da0a"
  curl -fL --retry 3 "$SDK_URL" -o "$SDK_ZIP"
  echo "$SDK_SHA256  $SDK_ZIP" | sha256sum -c -
  mkdir -p "$SDK_TMP/extract" "$ANDROID_HOME/cmdline-tools"
  unzip -q "$SDK_ZIP" -d "$SDK_TMP/extract"
  rm -rf "$ANDROID_HOME/cmdline-tools/latest"
  mv "$SDK_TMP/extract/cmdline-tools" "$ANDROID_HOME/cmdline-tools/latest"
  rm -rf "$SDK_TMP"
  trap - EXIT
fi

# The Termux d8/apksigner wrappers use the matching Android Build-Tools JARs.
# sdkmanager obtains the Android platform API JAR and the matching Build-Tools from Google.
yes | "$SDKMANAGER" --sdk_root="$ANDROID_HOME" --licenses >/dev/null 2>&1 || true
yes | "$SDKMANAGER" --sdk_root="$ANDROID_HOME" \
  "platforms;android-35" "build-tools;37.0.0" "platform-tools" >/dev/null 2>&1 || true

ANDROID_PLATFORM="android-35"
ANDROID_JAR="$ANDROID_HOME/platforms/$ANDROID_PLATFORM/android.jar"
test -d "$ANDROID_HOME/build-tools/37.0.0" || {
  echo "Android Build-Tools 37.0.0 was not installed by sdkmanager." >&2
  exit 1
}
test -s "$ANDROID_JAR" || {
  echo "Android API 35 android.jar was not installed by sdkmanager." >&2
  echo "SDK manager path: $SDKMANAGER" >&2
  exit 1
}

APKTOOL_VERSION="$(java -jar "$APKTOOL_JAR" --version 2>&1 | tail -n 1)"
[[ "$APKTOOL_VERSION" == "3.0.3" ]] || {
  echo "Unexpected Apktool version: $APKTOOL_VERSION" >&2
  exit 1
}
aapt2 version >/dev/null
d8 --version >/dev/null 2>&1 || d8 --help >/dev/null 2>&1
apksigner version >/dev/null 2>&1
zipalign -h >/dev/null 2>&1 || true

export APKTOOL_JAR ANDROID_JAR ANDROID_PLATFORM
export AAPT2="$(command -v aapt2)"
export SNAPDRAGON_AAPT2="$AAPT2"
export D8="$(command -v d8)"
export ZIPALIGN="$(command -v zipalign)"
export APKSIGNER="$(command -v apksigner)"

echo "Toolchain checks passed:"
echo "  Apktool: $(java -jar "$APKTOOL_JAR" --version 2>&1 | tail -n 1)"
echo "  Java:    $(java -version 2>&1 | head -n 1)"
echo "  AAPT2:   $AAPT2"
echo "  D8:      $D8"
echo "  zipalign:$ZIPALIGN"
echo "  apksigner:$APKSIGNER"
echo "  android.jar: $ANDROID_JAR"

# Compile a tiny Java class and run D8 so the JDK/API/D8 toolchain is tested
# before any APK assembly. Also exercise native zipalign on a disposable ZIP.
SMOKE_DIR="$(mktemp -d)"
trap 'rm -rf "$SMOKE_DIR"' EXIT
mkdir -p "$SMOKE_DIR/classes" "$SMOKE_DIR/dex"
cat > "$SMOKE_DIR/ToolchainSmoke.java" <<'JAVA'
public final class ToolchainSmoke {
    public static int value() { return 2300; }
}
JAVA
javac -source 8 -target 8 -classpath "$ANDROID_JAR" -d "$SMOKE_DIR/classes" "$SMOKE_DIR/ToolchainSmoke.java"
jar cf "$SMOKE_DIR/smoke.jar" -C "$SMOKE_DIR/classes" .
"$D8" --min-api 21 --lib "$ANDROID_JAR" --output "$SMOKE_DIR/dex" "$SMOKE_DIR/smoke.jar"
test -s "$SMOKE_DIR/dex/classes.dex"
python3 - "$SMOKE_DIR/zipalign-input.zip" <<'PYZIP'
from zipfile import ZipFile, ZIP_DEFLATED
import sys
with ZipFile(sys.argv[1], "w", ZIP_DEFLATED) as archive:
    archive.writestr("probe.txt", "SnapDragon zipalign smoke test")
PYZIP
"$ZIPALIGN" -f -p 4 "$SMOKE_DIR/zipalign-input.zip" "$SMOKE_DIR/zipalign-output.zip"
"$ZIPALIGN" -c -v 4 "$SMOKE_DIR/zipalign-output.zip" >/dev/null
rm -rf "$SMOKE_DIR"
trap - EXIT
echo "Java, android.jar, D8, and zipalign smoke tests passed."

if [[ "$CHECK_ONLY" == true ]]; then
  echo "Toolchain check completed. No APK was assembled, patched, built, or signed."
  exit 0
fi

# Create a persistent, random local TEST keystore without asking any questions.
# The private key and password file stay outside the repository.
SIGN_DIR="${SNAPDRAGON_SIGNING_DIR:-$HOME/.local/share/snapdragon-test-signing}"
KEYSTORE_PATH="$SIGN_DIR/snapdragon-test.p12"
PASSWORD_FILE="$SIGN_DIR/keystore-password.txt"
KEY_ALIAS="snapdragon-test"
mkdir -p "$SIGN_DIR"
chmod 700 "$SIGN_DIR"
if [[ ! -s "$KEYSTORE_PATH" || ! -s "$PASSWORD_FILE" ]]; then
  rm -f "$KEYSTORE_PATH" "$PASSWORD_FILE"
  KEYSTORE_PASSWORD="$(od -An -N32 -tx1 /dev/urandom | tr -d ' \n')"
  printf '%s' "$KEYSTORE_PASSWORD" > "$PASSWORD_FILE"
  chmod 600 "$PASSWORD_FILE"
  keytool -genkeypair -noprompt \
    -keystore "$KEYSTORE_PATH" \
    -storetype PKCS12 \
    -storepass "$KEYSTORE_PASSWORD" \
    -keypass "$KEYSTORE_PASSWORD" \
    -alias "$KEY_ALIAS" \
    -keyalg RSA -keysize 3072 -validity 10000 \
    -dname "CN=SnapDragon Test Key, OU=Local Testing, O=SnapDragon, C=US"
  chmod 600 "$KEYSTORE_PATH"
  echo "Created a new local TEST keystore: $KEYSTORE_PATH"
else
  KEYSTORE_PASSWORD="$(cat "$PASSWORD_FILE")"
  echo "Reusing this device's existing local TEST keystore: $KEYSTORE_PATH"
fi
export SNAPDRAGON_KEYSTORE_PASSWORD="$KEYSTORE_PASSWORD"
export SNAPDRAGON_KEY_PASSWORD="$KEYSTORE_PASSWORD"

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
ALIGNED_APK="$ROOT/SnapDragon-test-aligned.apk"
"$ZIPALIGN" -f -p 4 "$UNSIGNED_APK" "$ALIGNED_APK"
"$ZIPALIGN" -c -v 4 "$ALIGNED_APK"

echo "[4/6] Sign with the automatically generated local TEST keystore"
SIGNED_APK="$ROOT/SnapDragon-TEST-signed.apk"
"$APKSIGNER" sign \
  --ks "$KEYSTORE_PATH" \
  --ks-key-alias "$KEY_ALIAS" \
  --ks-pass env:SNAPDRAGON_KEYSTORE_PASSWORD \
  --key-pass env:SNAPDRAGON_KEY_PASSWORD \
  --out "$SIGNED_APK" \
  "$ALIGNED_APK"

echo "[5/6] Verify the signed TEST APK"
"$APKSIGNER" verify --verbose --print-certs "$SIGNED_APK"
NEW_CERT_SHA256="$(certificate_sha256 "$SIGNED_APK")"

echo "[6/6] Certificate comparison"
echo "Original APK certificate SHA-256: $ORIGINAL_CERT_SHA256"
echo "New TEST APK certificate SHA-256: $NEW_CERT_SHA256"
if [[ "$ORIGINAL_CERT_SHA256" == "$NEW_CERT_SHA256" ]]; then
  echo "Certificate result: MATCH"
else
  echo "Certificate result: DIFFERENT — this TEST APK cannot update the original installation."
fi
echo "TEST APK created locally: $SIGNED_APK"
echo "Local TEST keystore: $KEYSTORE_PATH"
echo "Keystore password is stored locally at: $PASSWORD_FILE (permissions 600)"
