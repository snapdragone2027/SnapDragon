#!/usr/bin/env bash
# Redirect direct ad-network endpoints to the SnapDragon Worker.
# Usage: bash scripts/patch-ads.sh [apk_work_dir]
set -euo pipefail

WORK="${1:-apk_work}"
[[ -d "$WORK" ]] || { echo "Missing decoded dir: $WORK" >&2; exit 1; }

# Patch Smali only. Use single-quoted sed expressions with literal \. escapes.
find "$WORK" -type f -name '*.smali' -print0 | while IFS= read -r -d '' file; do
  sed -i \
    -e 's/api\.pubnative\.net/snapdragon.bbtt77290.workers.dev/g' \
    -e 's/api\.inmobi\.com/snapdragon.bbtt77290.workers.dev/g' \
    -e 's/ads\.inmobi\.com/snapdragon.bbtt77290.workers.dev/g' \
    -e 's/api\.vungle\.com/snapdragon.bbtt77290.workers.dev/g' \
    -e 's/adx\.ads\.vungle\.com/snapdragon.bbtt77290.workers.dev/g' \
    -e 's/mediation-sg\.pangle\.io/snapdragon.bbtt77290.workers.dev/g' \
    -e 's/ssdk-sg\.pangle\.io/snapdragon.bbtt77290.workers.dev/g' \
    -e 's/api16-access-sg\.pangle\.io/snapdragon.bbtt77290.workers.dev/g' \
    -e 's/ssdk-va\.pangle\.io/snapdragon.bbtt77290.workers.dev/g' \
    "$file"
done

ADS='api[.]pubnative[.]net|api[.]inmobi[.]com|ads[.]inmobi[.]com|api[.]vungle[.]com|adx[.]ads[.]vungle[.]com|mediation-sg[.]pangle[.]io|ssdk-sg[.]pangle[.]io|api16-access-sg[.]pangle[.]io|ssdk-va[.]pangle[.]io'
if grep -rEn "$ADS" "$WORK" --include='*.smali'; then
  echo "ERROR: direct ad-network hosts remain after Ads patch." >&2
  exit 1
fi

echo "Ads patch applied: all listed ad-network hosts now target snapdragon.bbtt77290.workers.dev (Smali only)."
