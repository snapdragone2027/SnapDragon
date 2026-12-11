#!/usr/bin/env bash
# Usage: bash scripts/verify-gates.sh [apk_work_dir] [built_apk]
# Fails (exit 1) if the decoded tree still has Snaptube/ad-network traces.
set -uo pipefail
WORK="${1:-apk_work}"
APK="${2:-}"
FAIL=0
bad()  { echo "FAIL: $*"; FAIL=1; }
ok()   { echo "ok:   $*"; }
warn() { echo "warn: $*"; }

[ -d "$WORK" ] || { echo "Missing decoded dir: $WORK"; exit 1; }

# 1. Identity
grep -q 'package="com.snapdragon.customer"' "$WORK/AndroidManifest.xml" \
  && ok "package is com.snapdragon.customer" || bad "manifest package is not com.snapdragon.customer"
if grep -rq "com.snaptube.premium\\|com/snaptube/premium" "$WORK" --include="*.smali" --include="*.xml"; then
  bad "legacy com.snaptube.premium namespace remains"
else ok "no legacy namespace"; fi

# 2. Legacy backend and telemetry hosts (must all be redirected)
LEGACY='staging[.]api[.]snaptube[.]app|api[.]thejeu[.]com|online-config[.]thejeu[.]com|push[.]thejeu[.]com|upgrade[.]thejeu[.]com|a[.]gdfsnt[.]com'
if grep -rEq "$LEGACY" "$WORK" --include="*.smali" --include="*.xml"; then
  bad "legacy backend/telemetry host remains"; grep -rEn "$LEGACY" "$WORK" --include="*.smali" --include="*.xml" | head -20
else ok "no legacy backend/telemetry hosts"; fi

# 3. Ad-network hosts (must all go through the Worker / admin)
ADS='api[.]pubnative[.]net|api[.]inmobi[.]com|ads[.]inmobi[.]com|api[.]vungle[.]com|adx[.]ads[.]vungle[.]com|mediation-sg[.]pangle[.]io|ssdk-sg[.]pangle[.]io|api16-access-sg[.]pangle[.]io|ssdk-va[.]pangle[.]io'
if grep -rEq "$ADS" "$WORK" --include="*.smali"; then
  bad "direct ad-network host remains"; grep -rEn "$ADS" "$WORK" --include="*.smali" | head -20
else ok "no direct ad-network hosts"; fi

# 4. Force-upgrade / "install official Snaptube" traces (warning: review by hand)
if grep -rqi "no longer supported\\|force_upgrade\\|forceUpgrade" "$WORK/smali"* --include="*.smali" 2>/dev/null; then
  warn "force-upgrade code exists; make sure its URL/flow is neutralised"
fi
grep -rq "snaptube[.]com" "$WORK/res" --include="*.xml" 2>/dev/null && warn "snaptube.com still appears in resources"

# 5. Built APK checks (optional)
if [ -n "$APK" ]; then
  [ -f "$APK" ] || { bad "APK not found: $APK"; }
  if [ -f "$APK" ] && command -v aapt >/dev/null; then
    aapt dump badging "$APK" | grep -q "application-label:'SnapDragon'" \
      && ok "app label is SnapDragon" || bad "app label is not SnapDragon"
  fi
  if [ -f "$APK" ]; then
    unzip -p "$APK" 'classes*.dex' 2>/dev/null | grep -aq "RailwayVideoExtractor" \
      && ok "RailwayVideoExtractor present in DEX" || warn "RailwayVideoExtractor absent from DEX (Railway is fallback-only)"
  fi
fi

[ "$FAIL" -eq 0 ] && echo "ALL GATES PASSED" || echo "GATES FAILED"
exit "$FAIL"
