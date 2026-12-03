#!/usr/bin/env bash
set -euo pipefail
UNSIGNED="${1:-unsigned_snapdragon.apk}"
ALIGNED="aligned_snapdragon.apk"
SIGNED="snapdragon_signed.apk"

trap 'rm -f release.jks' EXIT

if [[ -n "${KEYSTORE_B64:-}" && -n "${KEYSTORE_PASS:-}" && -n "${KEY_ALIAS:-}" && -n "${KEY_PASS:-}" ]]; then
  echo "Using configured customer APK signing key."
  printf '%s' "$KEYSTORE_B64" | base64 -d > release.jks
  KS_PASS="$KEYSTORE_PASS"
  SIGN_ALIAS="$KEY_ALIAS"
  SIGN_KEY_PASS="$KEY_PASS"
elif [[ -z "${KEYSTORE_B64:-}" && -z "${KEYSTORE_PASS:-}" && -z "${KEY_ALIAS:-}" && -z "${KEY_PASS:-}" ]]; then
  echo "::warning::Legacy customer signing secrets are unavailable. Generating a one-time replacement signing key for this APK."
  KS_PASS="$(openssl rand -hex 24)"
  SIGN_ALIAS="snapdragon-customer"
  SIGN_KEY_PASS="$KS_PASS"
  keytool -genkeypair -noprompt -keystore release.jks -storepass "$KS_PASS" \
    -keypass "$SIGN_KEY_PASS" -alias "$SIGN_ALIAS" -keyalg RSA -keysize 2048 \
    -validity 10000 -dname "CN=SnapDragon Customer,O=SnapDragon"
else
  echo "::error::Customer signing secrets are only partially configured. Refusing to sign with an unknown key."
  exit 1
fi

zipalign -v -p 4 "$UNSIGNED" "$ALIGNED"
apksigner sign --ks release.jks --ks-pass "pass:$KS_PASS" \
  --ks-key-alias "$SIGN_ALIAS" --key-pass "pass:$SIGN_KEY_PASS" \
  --out "$SIGNED" "$ALIGNED"
apksigner verify --verbose --print-certs "$SIGNED"
echo "Output: $SIGNED"
