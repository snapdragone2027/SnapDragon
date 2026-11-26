#!/usr/bin/env bash
set -euo pipefail

# Reference 2 read-only audit: preserve original APK; inspect a derived copy only.
APK="${APK_PATH:-base.apk}"
OUT="${AUDIT_DIR:-reference2-audit}"
DECODED="$OUT/decoded"
mkdir -p "$OUT"
test -f "$APK" || { echo "Missing APK: $APK" >&2; exit 1; }

echo "[1/5] APK identity and metadata"
aapt dump badging "$APK" > "$OUT/badging.txt"
aapt dump permissions "$APK" > "$OUT/permissions.txt"
apkanalyzer manifest print "$APK" > "$OUT/manifest.xml" || true

echo "[2/5] Decode resources and manifest (no source decompilation)"
apktool d "$APK" -o "$DECODED" -f --no-src

echo "[3/5] Extract URL/domain candidates from APK bytes and decoded resources"
(strings -a "$APK"; grep -RahoE 'https?://[^"[:space:]<>]+' "$DECODED" 2>/dev/null || true) \
  | sed 's/[),;]$//' | sort -u > "$OUT/url-candidates.txt"
(strings -a "$APK"; grep -RahoEi '([A-Za-z0-9-]+\\.)+(snaptube|snaptubeapp|snapdragon|firebase|googleapis|googleusercontent|doubleclick|facebook|adjust|appsflyer| Branch|branch|onesignal)[A-Za-z0-9.-]*' "$DECODED" 2>/dev/null || true) \
  | sort -fu > "$OUT/domain-candidates.txt"

echo "[4/5] Search SnapTube and provider identity strings"
grep -RaniE 'snaptube|manc?on|byte|facebook|firebase|adjust|appsflyer|onesignal|doubleclick|admob|googleapis' "$DECODED" \
  > "$OUT/provider-string-matches.txt" || true

echo "[5/5] Inventory resource branding candidates"
find "$DECODED/res" -maxdepth 3 -type f \
  \( -iname '*icon*' -o -iname '*logo*' -o -iname '*banner*' -o -iname 'strings.xml' \) \
  | sort > "$OUT/branding-files.txt"

echo "APK audit complete: $OUT"
