#!/usr/bin/env bash
set -euo pipefail
OUT=diagnostics
rm -rf "$OUT"
mkdir -p "$OUT"
apktool d base.apk -o "$OUT/original" -f
{
  echo "=== About activity ==="
  find "$OUT/original" -path '*/com/snaptube/premium/user/activity/MeAboutActivity.smali' -print
  echo
  echo "=== Update method definitions and references ==="
  grep -RInE '(^\.method .*m1\(|->m1\(\)V|check_for_updates|about_update_up_to_date)' "$OUT/original"/smali* 2>/dev/null || true
  echo
  echo "=== Update resource references ==="
  grep -RInE 'check_for_updates|about_update_up_to_date|about_dialog_version' "$OUT/original"/res 2>/dev/null || true
  echo
  echo "=== Firebase configuration and app-owned initialization ==="
  grep -RInE 'firebase_database_url|google_app_id|google_api_key|google_storage_bucket|gcm_defaultSenderId|project_id|FirebaseInitHelper|FirebaseApp\.initializeApp|FirebaseDatabase|FirebaseRemoteConfig|FirebaseMessaging|FirebaseAnalytics' "$OUT/original"/res "$OUT/original"/smali* 2>/dev/null | head -n 2500 || true
  echo
  echo "=== Download coordinator call sites ==="
  grep -RInF 'AppCoordinatorUtil;->s(' "$OUT/original"/smali* 2>/dev/null || true
  echo
  echo "=== Migration and install references ==="
  grep -RInE 'AppCoordinatorUtil|DOWNLOAD_CHOOSE_FORMAT|InstallNewPackageActivity|selfupgrade|market://' "$OUT/original"/smali* 2>/dev/null | head -n 1500 || true
} > "$OUT/REPORT.txt"

find "$OUT/original" -path '*/MeAboutActivity.smali' -exec cp --parents {} "$OUT" \;
find "$OUT/original" -path '*/AppCoordinatorUtil.smali' -exec cp --parents {} "$OUT" \;
find "$OUT/original" -path '*/AndroidManifest.xml' -exec cp {} "$OUT/AndroidManifest.original.xml" \;
find "$OUT/original/res" -type f \( -name '*.xml' \) | grep -E 'layout|values' | while read -r f; do
  if grep -qE 'check_for_updates|about_update_up_to_date|about_dialog_version' "$f"; then
    cp --parents "$f" "$OUT"
  fi
done

# Preserve Firebase-specific source/configuration before removing the full decode tree.
find "$OUT/original"/smali* -type f \( -name '*FirebaseInitHelper*.smali' -o -name '*Firebase*Helper*.smali' \) -exec cp --parents {} "$OUT" \;
cp "$OUT/original/res/values/strings.xml" "$OUT/strings.original.xml"

rm -rf "$OUT/original"
echo "Original APK diagnostics collected."
