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
else
  echo "::error::All four persistent customer APK signing secrets are required. Refusing to generate a replacement key that would break in-place updates."
  exit 1
fi

zipalign -v -p 4 "$UNSIGNED" "$ALIGNED"
apksigner sign --ks release.jks --ks-pass "pass:$KS_PASS" \
  --ks-key-alias "$SIGN_ALIAS" --key-pass "pass:$SIGN_KEY_PASS" \
  --out "$SIGNED" "$ALIGNED"
apksigner verify --verbose --print-certs "$SIGNED"
echo "Output: $SIGNED"
