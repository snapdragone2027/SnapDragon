#!/usr/bin/env bash
set -euo pipefail
UNSIGNED="${1:-unsigned_snapdragon.apk}"
ALIGNED="aligned_snapdragon.apk"
SIGNED="snapdragon_signed.apk"

: "${KEYSTORE_B64:?Missing KEYSTORE_B64 secret}"
: "${KEYSTORE_PASS:?Missing KEYSTORE_PASS secret}"
: "${KEY_ALIAS:?Missing KEY_ALIAS secret}"
: "${KEY_PASS:?Missing KEY_PASS secret}"

printf '%s' "$KEYSTORE_B64" | base64 -d > release.jks
trap 'rm -f release.jks' EXIT
zipalign -v -p 4 "$UNSIGNED" "$ALIGNED"
apksigner sign --ks release.jks --ks-pass "pass:$KEYSTORE_PASS" \
  --ks-key-alias "$KEY_ALIAS" --key-pass "pass:$KEY_PASS" \
  --out "$SIGNED" "$ALIGNED"
apksigner verify --verbose "$SIGNED"
echo "Output: $SIGNED"
