#!/usr/bin/env bash
set -euo pipefail
SRC="${DEX_SOURCE:-reference2-dex/source}"
OUT="${LEGACY_ROUTE_AUDIT_DIR:-reference2-legacy-route-audit}"
mkdir -p "$OUT"
test -d "$SRC" || { echo "Missing JADX source tree: $SRC" >&2; exit 1; }

# Static inventory only. A match is evidence of a reference, not proof of runtime traffic.
HOSTS='api\.snaptube\.app|staging\.api\.snaptube\.app|staging\.push\.snaptube\.app|api\.thejeu\.com|staging\.api\.thejeu\.com|misc\.api\.thejeu\.com|img-app\.thejeu\.com|img-click\.thejeu\.com|www\.snaptubeapp\.com|dl-master\.snaptube\.app|snaptube-eb104\.firebaseio\.com|api\.snapcleanerapp\.com'
grep -RInE -C 6 "$HOSTS" "$SRC" > "$OUT/legacy-host-callsite-context.txt" || true

grep -RInE -C 5 '(/sm-video/c/story/|/video/simple/list|onlineConfig|availability|adapter|bookmark|/search|/visit|/video)' "$SRC" > "$OUT/legacy-route-path-context.txt" || true

grep -RInE -C 3 'new (Request|URL|URI)|\.url\(|\.method\(|\.post\(|\.get\(|OkHttpClient|Retrofit|HttpURLConnection|Request\.Builder|Call\.Factory|PhoenixApplication' "$SRC" > "$OUT/network-construction-candidates.txt" || true

MANIFEST="$SRC/resources/AndroidManifest.xml"
if [ -f "$MANIFEST" ]; then
  grep -nE -C 4 'intent-filter|data android:|provider|receiver|service|authorities|host=' "$MANIFEST" > "$OUT/manifest-integration-points.txt" || true
fi

find "$SRC" -type f -name '*.java' | wc -l > "$OUT/java-file-count.txt"
{
  echo "SnapDragon legacy-route static call-site inventory"
  echo "Java files scanned: $(cat "$OUT/java-file-count.txt")"
  echo "Host contexts: legacy-host-callsite-context.txt"
  echo "Route path contexts: legacy-route-path-context.txt"
  echo "Network construction candidates: network-construction-candidates.txt"
  echo "Manifest integration points: manifest-integration-points.txt (when present)"
  echo
  echo "LIMITATION: JADX output may be partial. Text matches do not prove a request executes."
  echo "Obfuscated callers, reflection, native code, dynamic config, and runtime-only URLs may be missed."
  echo "Do not replace endpoints until request/response contracts and dependent feature behavior are confirmed."
} > "$OUT/README.txt"
echo "Legacy route audit complete: $OUT"
