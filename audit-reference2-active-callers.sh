#!/usr/bin/env bash
set -euo pipefail
SRC="${DEX_SOURCE:-reference2-dex/source}"
OUT="${ACTIVE_AUDIT_DIR:-reference2-active-callers}"
mkdir -p "$OUT"
test -d "$SRC" || { echo "Missing JADX source tree: $SRC" >&2; exit 1; }

# Deliberately limited to active-scope identity, Firebase, ads and analytics.
# Do not add patterns for video retrieval/search/extraction, URL rewrite,
# YouTube signature, notifications, updates or bookmarks.
grep -RInE -C 3 \
  'FirebaseApp\.(initializeApp|getInstance)|FirebaseOptions\.Builder|FirebaseCrashlytics|FirebasePerformance|FirebaseRemoteConfig|google_app_id|google_api_key|gcm_defaultSenderId|project_id|firebase_database_url' \
  "$SRC" > "$OUT/firebase-call-sites.txt" || true

grep -RInE -C 4 \
  'InMobiSdk\.init|PAGSdk\.init|InmobiSdk|PangleSDK|Pubnative|MBridge|Mintegral|Vungle|AdConfig|AdPlacement|Consent' \
  "$SRC" > "$OUT/ads-call-sites.txt" || true

grep -RInE -C 4 \
  'SensorsDataAPI\.(startWithConfigOptions|sharedInstance|track)|SAConfigOptions|SensorsAnalytics|SensorsData' \
  "$SRC" > "$OUT/analytics-call-sites.txt" || true

grep -RInE -C 2 \
  'com\.snaptube\.premium|snaptubeapp\.com|snaptube-eb104|snapdragon' \
  "$SRC" > "$OUT/identity-and-owned-link-candidates.txt" || true

# Trace app-owned entry points for mediation consumers without touching protected flows.
grep -RInE -C 6 \
  'getConfig\\(|AdsPos\\.INTERSTITIAL_LAUNCH|INTERSTITIAL_LAUNCH|new si\\(|new zl1\\(|si\\.c\\(|zl1\\.a\\(' \
  "$SRC" > "$OUT/mediation-consumer-entrypoints.txt" || true

find "$SRC" -type f -name '*.java' | wc -l > "$OUT/java-file-count.txt"
{
  echo "Static targeted call-site pass"
  echo "Source: $SRC"
  echo "Java files: $(cat "$OUT/java-file-count.txt")"
  echo "This report is static evidence only; matches do not prove runtime execution."
  echo "Excluded feature groups were not targeted."
} > "$OUT/README.txt"

echo "Targeted active-scope pass complete: $OUT"
