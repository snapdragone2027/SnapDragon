#!/usr/bin/env bash
set -euo pipefail
OUT=diagnostics
rm -rf "$OUT"
mkdir -p "$OUT"
apktool d base.apk -o "$OUT/original" -f
{
  echo "=== About activity and legacy updater inventory ==="
  find "$OUT/original" -path '*/com/snaptube/premium/user/activity/MeAboutActivity.smali' -print
  echo
  echo "=== Update method definitions and references ==="
  grep -RInE '(^\.method .*m1\(|->m1\(\)V|check_for_updates|about_update_up_to_date)' "$OUT/original"/smali* 2>/dev/null || true
  echo
  echo "=== Update resource references ==="
  grep -RInE 'check_for_updates|about_update_up_to_date|about_dialog_version' "$OUT/original"/res 2>/dev/null || true
  echo
  echo "=== Complete legacy updater reference map ==="
  grep -RInE 'CheckSelfUpgradeManager|UpgradeConfig|selfupgrade|NormalUpdateActivity|ForceUpdateActivity|BaseUpgradeActivity|InstallNewPackageActivity|CheckSelfUpgradeReceiver|L[o]/u;|Lo/u;|->f\(Lcom/snaptube/premium/selfupgrade' "$OUT/original"/smali* "$OUT/original"/AndroidManifest.xml "$OUT/original"/res 2>/dev/null || true
  echo
  echo "=== About activity update call graph ==="
  ABOUT=$(find "$OUT/original"/smali* -path '*/com/snaptube/premium/user/activity/MeAboutActivity.smali' -print -quit)
  if [ -n "$ABOUT" ]; then
    grep -nE '^\.method|CheckSelfUpgradeManager|UpgradeConfig|->m1\(|->c1\(|->Z0\(|->p1\(|GitHubUpdater|setOnClickListener|invoke-' "$ABOUT" || true
  fi
  echo
  echo "=== Download coordinator call sites ==="
  grep -RInF 'AppCoordinatorUtil;->s(' "$OUT/original"/smali* 2>/dev/null || true
  echo
  echo "=== Migration and install references ==="
  grep -RInE 'AppCoordinatorUtil|DOWNLOAD_CHOOSE_FORMAT|InstallNewPackageActivity|selfupgrade|market://' "$OUT/original"/smali* 2>/dev/null | head -n 1500 || true
} > "$OUT/REPORT.txt"
find "$OUT/original" -path '*/MeAboutActivity*.smali' -exec cp --parents {} "$OUT" \;
find "$OUT/original" -path '*/CheckSelfUpgradeManager*.smali' -exec cp --parents {} "$OUT" \;
find "$OUT/original" -path '*/UpgradeConfig*.smali' -exec cp --parents {} "$OUT" \;
find "$OUT/original" -path '*/selfupgrade/*.smali' -exec cp --parents {} "$OUT" \;
find "$OUT/original" -name 'gc6.smali' -exec cp --parents {} "$OUT" \;
find "$OUT/original" -path '*/AppCoordinatorUtil.smali' -exec cp --parents {} "$OUT" \;
find "$OUT/original" -path '*/AndroidManifest.xml' -exec cp {} "$OUT/AndroidManifest.original.xml" \;
find "$OUT/original/res" -type f \( -name '*.xml' \) | grep -E 'layout|values' | while read -r f; do
  if grep -qE 'check_for_updates|about_update_up_to_date|about_dialog_version' "$f"; then
    cp --parents "$f" "$OUT"
  fi
done
rm -rf "$OUT/original"
echo "Original APK diagnostics collected."
