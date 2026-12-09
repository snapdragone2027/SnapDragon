#!/usr/bin/env bash
# Redirect direct ad-network endpoints to the SnapDragon Worker.
# Usage: bash scripts/patch-ads.sh [apk_work_dir]
set -euo pipefail

WORK="${1:-apk_work}"
WORKER="snapdragon.bbtt77290.workers.dev"

[[ -d "$WORK" ]] || { echo "Missing decoded dir: $WORK" >&2; exit 1; }

# Patch Smali only. Keep the escaped dots as single backslashes for sed BRE.
find "$WORK" -type f -name '*.smali' -print0 | while IFS= read -r -d '' file; do
  sed -i \
    -e "s/api\\.pubnative\\.net/$WORKER/g" \
    -e "s/api\\.inmobi\\.com/$WORKER/g" \
    -e "s/ads\\.inmobi\\.com/$WORKER/g" \
    -e "s/api\\.vungle\\.com/$WORKER/g" \
    -e "s/adx\\.ads\\.vungle\\.com/$WORKER/g" \
    -e "s/mediation-sg\\.pangle\\.io/$WORKER/g" \
    -e "s/ssdk-sg\\.pangle\\.io/$WORKER/g" \
    -e "s/api16-access-sg\\.pangle\\.io/$WORKER/g" \
    -e "s/ssdk-va\\.pangle\\.io/$WORKER/g" \
    "$file"
done

ADS='api[.]pubnative[.]net|api[.]inmobi[.]com|ads[.]inmobi[.]com|api[.]vungle[.]com|adx[.]ads[.]vungle[.]com|mediation-sg[.]pangle[.]io|ssdk-sg[.]pangle[.]io|api16-access-sg[.]pangle[.]io|ssdk-va[.]pangle[.]io'
if grep -rEn "$ADS" "$WORK" --include='*.smali'; then
  echo "ERROR: direct ad-network hosts remain after Ads patch." >&2
  exit 1
fi

echo "Ads patch applied: listed ad-network hosts now target $WORKER (Smali only)."
