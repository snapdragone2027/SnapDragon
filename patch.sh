#!/usr/bin/env bash
set -euo pipefail

APK="${APK_PATH:-base.apk}"
WORK_DIR="apk_work"
OUT_APK="unsigned_snapdragon.apk"
NEW_NAME="SnapDragon"

# Use Termux-safe temporary storage when /tmp is unavailable.
TMP_DIR="${TMPDIR:-$HOME/.cache/snapdragon-tmp}"
mkdir -p "$TMP_DIR"

# Allow a pinned local Apktool JAR (useful on Termux) without changing repo contents.
run_apktool() {
  if [ -n "${APKTOOL_JAR:-}" ]; then
    java -jar "$APKTOOL_JAR" "$@"
  else
    apktool "$@"
  fi
}

test -f "$APK" || { echo "Missing APK: $APK" >&2; exit 1; }
test -f "scripts/set-customer-package.py" || { echo "Missing package rename script" >&2; exit 1; }
test -f "scripts/rename-customer-namespace.py" || { echo "Missing namespace rename script" >&2; exit 1; }
test -f "scripts/rebrand-customer-visible-strings.py" || { echo "Missing safe branding script" >&2; exit 1; }

rm -f "$OUT_APK"
# Always decode the verified base APK from scratch; stale apk_work output is never reused.
rm -rf -- "$WORK_DIR"
run_apktool d "$APK" -o "$WORK_DIR" -f

# TEMP YOUTUBE EXTRACTION DIAGNOSTIC.
# Runs against the freshly decoded base APK before any overlay or patch changes.
# Output is informational only; diagnostics must never fail the APK build.
if [ "${SNAPDRAGON_YT_DIAG:-1}" = "1" ]; then
  echo "########## YOUTUBE EXTRACTION DIAGNOSTIC ##########"

  echo "===== 1) Unconfirmed_download ====="
  grep -rn 'Unconfirmed_download' "$WORK_DIR"/smali*/ --include="*.smali" 2>/dev/null > "$TMP_DIR/yt_diag_unconfirmed.txt" || true
  head -50 "$TMP_DIR/yt_diag_unconfirmed.txt" || true

  echo "===== 2) Extraction classes ====="
  grep -rln 'PluginProvider\|sites/Youtube\|youtube/Parser\|JavaScriptEnvironment\|BaseVideoUrlExtractor\|PoToken\|parsePlayerResponse\|YouTubeDataAdapterCompat\|YouTubeDataAdapter' "$WORK_DIR"/smali*/ --include="*.smali" 2>/dev/null > "$TMP_DIR/yt_diag_classes.txt" || true
  sort -u "$TMP_DIR/yt_diag_classes.txt" > "$TMP_DIR/yt_diag_classes_sorted.txt" || true
  head -60 "$TMP_DIR/yt_diag_classes_sorted.txt" || true

  echo "===== 3) Extraction-related domains in smali (WHERE are they referenced?) ====="
  grep -rn 'api\.thejeu\.com\|online-config\.thejeu\.com\|staging\.api\.snaptube\.app\|api\.snaptube\.app' "$WORK_DIR"/smali*/ --include="*.smali" 2>/dev/null > "$TMP_DIR/yt_diag_domains.txt" || true
  head -80 "$TMP_DIR/yt_diag_domains.txt" || true

  echo "===== 4) JavaScriptEnvironment.smali (first 120 lines) ====="
  find "$WORK_DIR" -path '*JavaScriptEnvironment.smali' -exec head -120 {} \;

  echo "===== 5) BaseVideoUrlExtractor.smali (first 120 lines) ====="
  find "$WORK_DIR" -path '*BaseVideoUrlExtractor.smali' -exec head -120 {} \;

  echo "===== 6) YouTubeDataAdapterCompat class + methods ====="
  find "$WORK_DIR" -path '*YouTubeDataAdapterCompat.smali' -exec head -80 {} \;

  echo "########## END YOUTUBE EXTRACTION DIAGNOSTIC ##########"
fi


# TEMP diagnostic only: inspect the real decoded protobuf asset before any patching.
# Every diagnostic command is fail-open and must never block the APK build.
if [ "${SNAPDRAGON_PROTOBUF_DEBUG:-0}" = "1" ]; then
  echo "===== TEMP DEBUG: group2_tab_response_search protobuf structure ====="
  DEBUG_ASSET="$WORK_DIR/assets/group2_tab_response_search"
  if [ -s "$DEBUG_ASSET" ]; then
    if command -v protoc >/dev/null 2>&1; then
      echo "----- protoc --decode_raw BEGIN -----"
      protoc --decode_raw < "$DEBUG_ASSET" || echo "[WARN] protoc --decode_raw failed; continuing patch.sh."
      echo "----- protoc --decode_raw END -----"
    else
      echo "[WARN] protoc is not installed; skipping protobuf decode."
    fi
    echo "----- RAW MATCH OFFSETS / HEX CONTEXT BEGIN -----"
    python3 - "$DEBUG_ASSET" <<'PY'
from pathlib import Path
import sys

try:
    path = Path(sys.argv[1])
    data = path.read_bytes()
    needle = b"snaptubeapp.com"
    start = 0
    count = 0
    while True:
        offset = data.find(needle, start)
        if offset < 0:
            break
        count += 1
        left = max(0, offset - 12)
        right = min(len(data), offset + len(needle) + 12)
        print(f"match {count}: offset={offset}, hex={data[left:right].hex(' ')}")
        start = offset + 1
    print(f"TOTAL={count}")
except Exception as exc:
    print(f"[WARN] match instrumentation failed: {type(exc).__name__}: {exc}")
PY
    echo "----- RAW MATCH OFFSETS / HEX CONTEXT END -----"
  else
    echo "[WARN] decoded asset missing or empty: $DEBUG_ASSET"
  fi
  echo "===== END TEMP DEBUG ====="
fi

echo "===== YOUTUBE BASE.JS DIAG v3 ====="

VIDEO_ID="dQw4w9WgXcQ"
EMBED_URL="https://www.youtube.com/embed/${VIDEO_ID}"
CURL_UA="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
BASE_JS_URL=""
BASE_JS=""
BASE_JS_FILE="$TMP_DIR/yt_base_js_v3.js"

echo "--- 1) Fetch embed page ---"
if PAGE=$(curl -sSL --max-time 30 "$EMBED_URL" 2>"$TMP_DIR/embed_err.txt"); then
  EMBED_CURL_EXIT=0
else
  EMBED_CURL_EXIT=$?
  PAGE=""
fi
printf 'Page size: %s\n' "${#PAGE}"
echo "embed curl exit: $EMBED_CURL_EXIT"
if [ -s "$TMP_DIR/embed_err.txt" ]; then
  echo "embed_err.txt:"
  sed -n '1,10p' "$TMP_DIR/embed_err.txt" || true
else
  echo "embed_err.txt: [empty]"
fi

echo "--- 2) Extract player version ---"
PLAYER_CSS_PATH=$(printf '%s' "$PAGE" | grep -oE '/s/player/[a-f0-9]{8,}/www-player\.css' 2>/dev/null | head -1 || true)
if [ -n "$PLAYER_CSS_PATH" ]; then
  PLAYER_VERSION=$(printf '%s\n' "$PLAYER_CSS_PATH" | sed -E 's#^/s/player/([a-f0-9]{8,})/www-player\.css$#\1#' || true)
else
  PLAYER_VERSION=""
fi
echo "Player CSS path: ${PLAYER_CSS_PATH:-NOT_FOUND}"
echo "Player version: ${PLAYER_VERSION:-NOT_FOUND}"

echo "--- 3) base.js URL ---"
if [ -n "$PLAYER_VERSION" ]; then
  BASE_JS_URL="https://www.youtube.com/s/player/${PLAYER_VERSION}/base.js"
  echo "BASE_JS_URL: $BASE_JS_URL"
else
  echo "BASE_JS_URL: NOT_AVAILABLE"
fi

echo "--- 4) Test base.js URL (multiple methods) ---"
: > "$TMP_DIR/head_headers.txt"
: > "$TMP_DIR/head_err.txt"
: > "$TMP_DIR/get_err.txt"
: > "$BASE_JS_FILE"

echo "--- 4a) HEAD request ---"
if [ -n "$BASE_JS_URL" ]; then
  if HEAD_META=$(curl -sSIL --max-time 30 -H "User-Agent: $CURL_UA" -H "Referer: https://www.youtube.com/" -D "$TMP_DIR/head_headers.txt" -o /dev/null -w 'HTTP_CODE:%{http_code}\nSIZE:%{size_download}\nTIME:%{time_total}\n' "$BASE_JS_URL" 2>"$TMP_DIR/head_err.txt"); then
    HEAD_EXIT=0
  else
    HEAD_EXIT=$?
  fi
  printf '%s\n' "$HEAD_META"
  echo "head exit: $HEAD_EXIT"
  echo "HEAD response headers:"
  sed -n '1,25p' "$TMP_DIR/head_headers.txt" || true
  echo "head_err.txt:"
  if [ -s "$TMP_DIR/head_err.txt" ]; then sed -n '1,10p' "$TMP_DIR/head_err.txt" || true; else echo "[empty]"; fi
else
  echo "HEAD skipped: player version unavailable"
fi

echo "--- 4b) GET request with UA ---"
if [ -n "$BASE_JS_URL" ]; then
  if GET_META=$(curl -sSL --max-time 60 \
    -H "User-Agent: $CURL_UA" \
    -H "Referer: https://www.youtube.com/" \
    -w 'HTTP_CODE:%{http_code}\nSIZE:%{size_download}\nTIME:%{time_total}\n' \
    -o "$BASE_JS_FILE" "$BASE_JS_URL" 2>"$TMP_DIR/get_err.txt"); then
    GET_EXIT=0
  else
    GET_EXIT=$?
  fi
  printf '%s\n' "$GET_META"
  echo "get exit: $GET_EXIT"
  echo "get_err.txt:"
  if [ -s "$TMP_DIR/get_err.txt" ]; then sed -n '1,10p' "$TMP_DIR/get_err.txt" || true; else echo "[empty]"; fi
  GET_SIZE=$(wc -c < "$BASE_JS_FILE" 2>/dev/null | tr -d ' ' || echo 0)
  echo "base.js size: $GET_SIZE"
  if [ "$GET_SIZE" -gt 1000 ]; then BASE_JS=$(cat "$BASE_JS_FILE"); fi
else
  echo "GET skipped: player version unavailable"
  echo "get exit: SKIPPED"
fi

echo "--- 4c) Try alternate base.js URLs ---"
if [ -n "$PLAYER_VERSION" ]; then
  for alt_url in \
    "https://www.youtube.com/s/player/${PLAYER_VERSION}/base.js" \
    "https://www.youtube.com/s/player/${PLAYER_VERSION}/player_ias.vflset/en_US/base.js" \
    "https://www.youtube.com/s/player/${PLAYER_VERSION}/tv-player-ias.vflset/tv-player-ias.js" \
    "https://www.youtube.com/s/player/${PLAYER_VERSION}/tv-player-ias.vflset/base.js"; do
    echo "--- Trying: $alt_url ---"
    : > "$TMP_DIR/alt_base_js.tmp"
    : > "$TMP_DIR/alt_err.txt"
    if ALT_META=$(curl -sSL --max-time 30 -H "User-Agent: $CURL_UA" -H "Referer: https://www.youtube.com/" -o "$TMP_DIR/alt_base_js.tmp" -w 'HTTP_CODE:%{http_code}\nSIZE:%{size_download}\nTIME:%{time_total}\n' "$alt_url" 2>"$TMP_DIR/alt_err.txt"); then
      ALT_EXIT=0
    else
      ALT_EXIT=$?
    fi
    ALT_SIZE=$(wc -c < "$TMP_DIR/alt_base_js.tmp" 2>/dev/null | tr -d ' ' || echo 0)
    printf '%s\n' "$ALT_META"
    echo "  CURL_EXIT=$ALT_EXIT SIZE_BYTES=$ALT_SIZE"
    if [ "$ALT_SIZE" -gt 1000 ] && [ "${#BASE_JS}" -le 1000 ]; then
      cp "$TMP_DIR/alt_base_js.tmp" "$BASE_JS_FILE"
      BASE_JS=$(cat "$BASE_JS_FILE")
      echo "  SELECTED_AS_BASE_JS=yes"
    fi
    if [ -s "$TMP_DIR/alt_err.txt" ]; then sed -n '1,5p' "$TMP_DIR/alt_err.txt" || true; fi
  done
else
  echo "Alternate URL tests skipped: player version unavailable"
fi

echo "--- 5) If base.js content available ---"
if [ "${#BASE_JS}" -gt 1000 ]; then
  echo "base.js is available! Size: ${#BASE_JS}"
  echo "--- 5a) pot_cms / pot_csms ---"
  printf '%s' "$BASE_JS" | grep -oE 'pot_cms|pot_csms' 2>/dev/null | sort | uniq -c || true
  echo "--- 5b) pot patterns ---"
  printf '%s' "$BASE_JS" | grep -oE '[a-zA-Z_]{3,}pot[a-zA-Z_]{3,}' 2>/dev/null | sort | uniq -c | head -30 || true
  echo "--- 5c) dec patterns ---"
  printf '%s' "$BASE_JS" | grep -oE '[a-zA-Z_]{3,}dec[a-zA-Z_]{3,}' 2>/dev/null | sort | uniq -c | head -20 || true
  echo "--- 5d) Preview ---"
  printf '%s' "$BASE_JS" | cut -c1-3000 || true
else
  echo "base.js NOT available (size: ${#BASE_JS})"
fi

echo "===== END YOUTUBE BASE.JS DIAG v3 ====="


echo "===== POTOKEN DIAG ====="

echo "--- 1) Search all PoToken-related files ---"
find "$WORK_DIR" -type f \( -name '*BotGuard*' -o -name '*PoToken*' -o -name '*PotToken*' -o -name '*GetPot*' \) > "$TMP_DIR/potoken_files.txt" 2>/dev/null || true
cat "$TMP_DIR/potoken_files.txt"

echo "--- 2) Search GetPot references ---"
grep -rn 'GetPot\|getPot\|jnn-pa\|BoqService\|\$rpc' \
"$WORK_DIR"/smali*/com/snaptube/extractor/pluginlib/youtube/ \
--include="*.smali" > "$TMP_DIR/getpot_refs.txt" 2>/dev/null || true
head -50 "$TMP_DIR/getpot_refs.txt"

echo "--- 3) Search PoToken provider references ---"
grep -rn 'getPoTokenProvider\|addPoToken\|addPlayerPoToken' \
"$WORK_DIR"/smali*/com/snaptube/extractor/pluginlib/youtube/ \
--include="*.smali" > "$TMP_DIR/potoken_refs.txt" 2>/dev/null || true
head -40 "$TMP_DIR/potoken_refs.txt"

echo "--- 4) Parser.smali streamingData section ---"
PARSER_FILE=$(find "$WORK_DIR" -path '*/youtube/Parser.smali' 2>/dev/null | head -1)
if [ -n "$PARSER_FILE" ]; then
  echo "Parser: $PARSER_FILE"
  grep -n -B5 -A20 'streamingData\|adaptiveFormats\|formats' "$PARSER_FILE" > "$TMP_DIR/parser_streaming.txt" 2>/dev/null || true
  head -100 "$TMP_DIR/parser_streaming.txt"
else
  echo "[WARN] Parser.smali not found"
fi

echo "--- 5) BotGuard/PoToken class contents (ROT13 + hex) ---"
if [ -f "$TMP_DIR/potoken_files.txt" ]; then
  echo "=== BOTGUARD_FILES_B64_START ==="
  while IFS= read -r f; do
    [ -f "$f" ] || continue
    base=$(basename "$f")
    dir=$(dirname "$f" | sed 's|.*/smali[^/]*/||; s|/|_|g')
    echo "===== FILE_BEGIN \${dir}__\${base} ====="
    tr 'A-Za-z' 'N-ZA-Mn-za-m' < "$f" | xxd -p -c 60
    echo "===== FILE_END \${dir}__\${base} ====="
  done < "$TMP_DIR/potoken_files.txt"
  echo "=== BOTGUARD_FILES_B64_END ==="
fi

echo "===== END POTOKEN DIAG ====="

echo "===== BASEPOTOKEN WEBVIEW ====="

FILE=$(find "$WORK_DIR" -path '*BaseJsPatchPoTokenWebView.smali' 2>/dev/null | head -1)
if [ -n "$FILE" ] && [ -f "$FILE" ]; then
  echo "FILE: $FILE"
  echo "LINES: $(wc -l < "$FILE")"
  echo "SIZE: $(stat -c 'size_bytes=%s' "$FILE")"

  echo "=== CONTENT_HEX_START ==="
  tr 'A-Za-z' 'N-ZA-Mn-za-m' < "$FILE" | xxd -p -c 60
  echo "=== CONTENT_HEX_END ==="
else
  echo "BaseJsPatchPoTokenWebView.smali NOT FOUND"
fi

echo "===== END BASEPOTOKEN WEBVIEW ====="

# BASEPOTOKEN ANALYSIS: concise source-level diagnostic (informational only).
# Each section is capped at 500 printed lines; the total is always reported.
echo "===== BASEPOTOKEN ANALYSIS ====="
FILE=$(find "$WORK_DIR" -path '*BaseJsPatchPoTokenWebView.smali' 2>/dev/null | head -1)
if [ -n "$FILE" ] && [ -f "$FILE" ]; then
  echo "FILE: $FILE"
  echo "LINES: $(wc -l < "$FILE")"
  echo "SIZE: $(stat -c 'size_bytes=%s' "$FILE")"

  print_diag_section() {
    local title="$1"
    local output="$2"
    local total
    total=$(wc -l < "$output" 2>/dev/null || echo 0)
    echo "--- $title (total_lines=$total; showing_first_500) ---"
    head -500 "$output" || true
    if [ "$total" -gt 500 ]; then
      echo "[TRUNCATED] $title: total=$total, shown=500"
    fi
  }

  grep -n '^\.method' "$FILE" > "$TMP_DIR/basepotoken_methods.txt" 2>/dev/null || true
  print_diag_section "1) All method signatures" "$TMP_DIR/basepotoken_methods.txt"

  grep -n 'const-string' "$FILE" > "$TMP_DIR/basepotoken_const_strings.txt" 2>/dev/null || true
  print_diag_section "2) All const-string (URLs, class names, keys)" "$TMP_DIR/basepotoken_const_strings.txt"

  grep -n 'invoke-' "$FILE" > "$TMP_DIR/basepotoken_invokes.txt" 2>/dev/null || true
  print_diag_section "3) All invoke-* (calls)" "$TMP_DIR/basepotoken_invokes.txt"

  grep -n '^\.field' "$FILE" > "$TMP_DIR/basepotoken_fields.txt" 2>/dev/null || true
  print_diag_section "4) All field declarations" "$TMP_DIR/basepotoken_fields.txt"

  grep -n -i 'potoken\|pot\|getpot\|boq' "$FILE" > "$TMP_DIR/basepotoken_pot_matches.txt" 2>/dev/null || true
  print_diag_section "5) Methods with PoToken/pot/GetPot/Boq" "$TMP_DIR/basepotoken_pot_matches.txt"

  grep -n -A 80 '<init>' "$FILE" | head -120 > "$TMP_DIR/basepotoken_constructor.txt" 2>/dev/null || true
  print_diag_section "6) Constructor (<init>) full body (up to 120 lines)" "$TMP_DIR/basepotoken_constructor.txt"

  grep -n -i 'getpotokenprovider\|potokenwebview\|botguard\|jnn-pa\|boqservice' "$FILE" > "$TMP_DIR/basepotoken_botguard_refs.txt" 2>/dev/null || true
  print_diag_section "7) BotGuard/PoToken/jnn-pa/BoqService references" "$TMP_DIR/basepotoken_botguard_refs.txt"
else
  echo "[WARN] BaseJsPatchPoTokenWebView.smali NOT FOUND"
fi
echo "===== END BASEPOTOKEN ANALYSIS ====="



echo "===== POTOKEN MAIN WEBVIEW CLASS ====="

FILE=$(find "$WORK_DIR" -path '*PoTokenWebView.smali' 2>/dev/null | head -1)
if [ -n "$FILE" ]; then
  echo "FILE: $FILE"
  echo "LINES: $(wc -l < "$FILE")"
  echo "--- Methods ---"
  grep -n '^\.method' "$FILE"
  echo "--- Const strings ---"
  grep -n 'const-string' "$FILE"
else
  echo "WARNING: PoTokenWebView.smali not found"
fi
echo "===== END ====="

echo "===== BASE JS PATCH IMPORTANT METHODS ====="

FILE=$(find "$WORK_DIR" -path '*BaseJsPatchPoTokenWebView.smali' 2>/dev/null | head -1)
if [ -n "$FILE" ]; then
  for method in 'U(' 'Y(' 'x(' 't0(' 'y(' 's0(' 'c0('; do
    echo "===== METHOD $method ====="
    grep -n -A 60 "\.method public.*${method}" "$FILE" | head -80
  done
else
  echo "WARNING: BaseJsPatchPoTokenWebView.smali not found"
fi
echo "===== END METHODS ====="

echo "===== YOUTUBE HOST AND URL SEARCH ====="

grep -rn 'youtube\.com\|youtubei\|youtu\.be\|googleapis\|jnn-pa\|/youtubei/\|googlevideo' "$WORK_DIR"/smali*/com/snaptube/extractor/pluginlib/youtube/ 2>/dev/null | head -40

echo "===== END YOUTUBE URL SEARCH ====="

echo "===== PARSER POTOKEN METHODS ====="

PARSER=$(find "$WORK_DIR" -path '*Parser.smali' 2>/dev/null | head -1)
if [ -n "$PARSER" ]; then
  echo "PARSER FILE: $PARSER"
  echo "LINES: $(wc -l < "$PARSER")"
  for method in 'addPoToken' 'addPlayerPoToken' 'getPoTokenProvider'; do
    echo "===== PARSER: $method ====="
    grep -n -A 40 "\.method.*${method}" "$PARSER" | head -60
  done
else
  echo "WARNING: Parser.smali not found"
fi
echo "===== END PARSER POTOKEN METHODS ====="




test -s "$WORK_DIR/AndroidManifest.xml" || { echo "Fresh Apktool decode did not produce AndroidManifest.xml" >&2; exit 1; }
test -d "$WORK_DIR/smali" || { echo "Fresh Apktool decode did not produce the primary Smali tree" >&2; exit 1; }

# Replace only the JavaScriptEnvironment class with the source extracted from the
# newer APK. Keep its original multidex location and fully-qualified descriptor.
JS_ENV_OVERLAY="$(dirname "$0")/overlays/smali_classes5/com/snaptubeapp/videoextractor/jsbridge/JavaScriptEnvironment.smali"
JS_ENV_TARGET="$WORK_DIR/smali_classes5/com/snaptubeapp/videoextractor/jsbridge/JavaScriptEnvironment.smali"
test -s "$JS_ENV_OVERLAY" || { echo "Missing JavaScriptEnvironment overlay: $JS_ENV_OVERLAY" >&2; exit 1; }
test -d "$WORK_DIR/smali_classes5" || { echo "Expected smali_classes5 in decoded APK" >&2; exit 1; }
mkdir -p "$(dirname "$JS_ENV_TARGET")"
cp "$JS_ENV_OVERLAY" "$JS_ENV_TARGET"
grep -q '^.class public Lcom/snaptubeapp/videoextractor/jsbridge/JavaScriptEnvironment;' "$JS_ENV_TARGET"
grep -q '^.method public static compileOrThrow(Ljava/lang/String;)V' "$JS_ENV_TARGET"
grep -q '^.method public static varargs run(Ljava/lang/String;Ljava/lang/String;\[Ljava/lang/String;)Ljava/lang/String;' "$JS_ENV_TARGET"
echo "Updated JavaScriptEnvironment overlay installed in smali_classes5."

# Count Smali files containing known ad-network / ad-display markers before the integrated patch.
count_ad_smali_files() {
  local count
  count="$(grep -r -E -i "pubnative|inmobi|vungle|pangle|adView|showAd|loadAd" "$WORK_DIR"/smali* --include="*.smali" -l 2>/dev/null | wc -l || true)"
  printf "%s" "$count"
}
AD_FILES_BEFORE="$(count_ad_smali_files)"
echo "AD_SMALI_FILES_BEFORE_PATCH=$AD_FILES_BEFORE"

# Apply the repository's integrated ad-removal Smali patch before any namespace/customer rewrites.
AD_REMOVAL_PATCH="$(dirname "$0")/SNAPDRAGON_AD_REMOVAL_INTEGRATED.patch"
test -s "$AD_REMOVAL_PATCH" || { echo "Missing integrated ad-removal patch: $AD_REMOVAL_PATCH" >&2; exit 1; }
(
  cd "$WORK_DIR"
  patch -p1 < "../$AD_REMOVAL_PATCH"
)
echo "Integrated SnapDragon ad-removal patch applied."

# Disable the original SnapTube/Falcon ad configuration and callback endpoints.
OWNER_AD_PATCH="$(dirname "$0")/SNAPDRAGON_OWNER_AD_ENDPOINTS_DISABLE.patch"
test -s "$OWNER_AD_PATCH" || { echo "Missing legacy ad endpoint disable patch: $OWNER_AD_PATCH" >&2; exit 1; }
(
  cd "$WORK_DIR"
  patch --forward --batch -p1 < "../$OWNER_AD_PATCH"
)
echo "Legacy SnapTube/Falcon ad configuration endpoints disabled."

# Apply separate, source-verified SnapDragon Ads Smali patches; keep the integrated patch unchanged.
python3 scripts/apply-snapdragon-ads-smali-patches.py "$WORK_DIR"

# Disable legacy ad SDK/keeper activities, services, and receivers while retaining
# the app-owned splash activities that host first-party SnapDragon campaigns.
python3 scripts/disable-legacy-ad-manifest-components.py "$WORK_DIR"

# Remove retired third-party ad SDK classes only when no remaining app code references them.
python3 scripts/remove-unused-legacy-ad-sdk-classes.py "$WORK_DIR"

# Remove SnapTube's native ad-daemon libraries from every packaged ABI.
# These JNI libraries export NativeDaemonAPI20/21 ad-keeper entry points.
# Keep the removal explicit and fail-safe: only the four audited paths are targeted.
python3 - "$WORK_DIR" <<'PY'
from pathlib import Path
import sys

root = Path(sys.argv[1])
relative_paths = (
    "lib/arm64-v8a/libdaemon_api20.so",
    "lib/arm64-v8a/libdaemon_api21.so",
    "lib/armeabi-v7a/libdaemon_api20.so",
    "lib/armeabi-v7a/libdaemon_api21.so",
)
removed = []
missing = []
for relative in relative_paths:
    target = root / relative
    if target.is_file():
        target.unlink()
        removed.append(relative)
    else:
        missing.append(relative)

print("Removed audited legacy native ad-daemon libraries:", len(removed))
for item in removed:
    print("  REMOVED", item)
for item in missing:
    print("  NOT PRESENT", item)

# Ensure none of the targeted native daemons survive in the decoded APK tree.
remaining = [str(p.relative_to(root)) for p in root.glob("lib/*/libdaemon_api2*.so")]
if remaining:
    raise SystemExit("Legacy native ad-daemon libraries remain: " + ", ".join(remaining))
PY

# Disable the legacy PubNative VAST cache bridge in AdVastWebView.
# This helper exists only to serve the retired SnaptubeNativeAdModel VAST payload.
# Return null (no cached ad response) while preserving the method signature and callers.
python3 - "$WORK_DIR" <<'PY'
from pathlib import Path
import sys

root = Path(sys.argv[1])
candidates = sorted(root.glob("smali*/**/AdVastWebView.smali"))
if len(candidates) != 1:
    raise SystemExit(
        "AdVastWebView location safety check failed: expected exactly one "
        f"class file across decoded Smali trees, found {len(candidates)}: "
        + ", ".join(str(path) for path in candidates)
    )
target = candidates[0]
lines = target.read_text(encoding="utf-8").splitlines(keepends=True)
starts = [i for i, line in enumerate(lines) if line.lstrip().startswith(".method ") and "getCacheInputStream(" in line]
if len(starts) != 1:
    raise SystemExit(f"Expected exactly one getCacheInputStream method in {target}; found {len(starts)}")
method_start = starts[0]
method_end = next(
    (i for i in range(method_start + 1, len(lines)) if lines[i].lstrip().startswith(".end method")),
    None,
)
if method_end is None:
    raise SystemExit(f"Unterminated getCacheInputStream method in {target}")
header = lines[method_start]
newline = "\n" if lines[method_end].endswith("\n") else ""
new_method = [
    header,
    "    .locals 1\n",
    "    const/4 v0, 0x0\n",
    "    return-object v0\n",
    ".end method" + newline,
]
lines[method_start:method_end + 1] = new_method
updated = "".join(lines)
for forbidden in (
    "Lnet/pubnative/mediation/adapter/model/SnaptubeNativeAdModel;",
    "getAdVastFile()",
):
    if forbidden in updated:
        raise SystemExit(f"Legacy VAST model reference remains in {target}: {forbidden}")
target.write_text(updated, encoding="utf-8")
print("AdVastWebView legacy VAST cache bridge disabled: returns null; signature preserved.")
PY

# Bundle the single Worker endpoint configuration consumed by SnapDragonAds.
test -s "ads/snapdragon_ads_config.json" || { echo "Missing ads/snapdragon_ads_config.json" >&2; exit 1; }
mkdir -p "$WORK_DIR/assets"
cp "ads/snapdragon_ads_config.json" "$WORK_DIR/assets/snapdragon_ads_config.json"
echo "SnapDragon Ads Worker config bundled."

# Repeat the exact file-count diagnostic immediately after patch application.
AD_FILES_AFTER="$(count_ad_smali_files)"
echo "AD_SMALI_FILES_AFTER_PATCH=$AD_FILES_AFTER"
echo "AD_SMALI_FILES_DELTA=$((AD_FILES_BEFORE - AD_FILES_AFTER))"

# Ad-network string audit: write to a file so grep/head cannot cause a broken pipe.
grep -rn "pubnative\|inmobi\|vungle\|pangle" apk_work/ \
  --include="*.smali" \
  | grep "const-string" \
  | grep -v "snapdragon\.bbtt77290" \
  > "$TMP_DIR/ad_audit.txt" 2>/dev/null || true

echo "=== Ad networks found ==="
wc -l "$TMP_DIR/ad_audit.txt" 2>/dev/null || echo "0 lines"
head -30 "$TMP_DIR/ad_audit.txt" 2>/dev/null || true

# AdMob audit: capture IDs immediately after decompilation, before any customer patches.
grep -rn --include="*.smali" --include="*.xml" --include="*.json" -- "ca-app-pub-" "$WORK_DIR" > "$TMP_DIR/admob_audit.txt" 2>&1 || true

echo "=== AdMob IDs found ==="
cat "$TMP_DIR/admob_audit.txt" | head -50

# Diagnostic only: locate any APK-side forced-upgrade text or Snaptube download URL
# immediately after Apktool decompilation, before any customer patching occurs.
{
  echo "=== Force-update / unsupported-version text search in decompiled APK ==="
  grep -r "snaptube.com\\|no longer supported\\|لم يعد مدعوم\\|force_upgrade\\|forceUpgrade\\|FORCE_UPDATE" "$WORK_DIR"/ \
    --include="*.smali" --include="*.xml" --include="*.json" | head -40 || true
  echo "=== End force-update diagnostic ==="
} | tee force_update_diagnostic.txt

# Trace the force-upgrade screen from resource IDs to the Smali code that opens it.
{
  echo "=== Force-upgrade screen wiring ==="
  echo "--- Layout and string resource references ---"
  grep -r -n -E 'activity_force_upgrade|force_update_subtitle|force_upgrade_dialog_title|upgrade_dialog' "$WORK_DIR"/ \
    --include='*.smali' --include='*.xml' | head -100 || true
  echo "--- Upgrade-related Smali constants and method references ---"
  grep -r -n -i -E 'force.?upgrade|force.?update|upgrade.?url|upgradeUrl|upgrade_link|update.?required|no longer supported|snaptube\.com' "$WORK_DIR"/smali* \
    --include='*.smali' | head -160 || true
  echo "--- GlobalConfig homepage getters and config keys ---"
  grep -n -E -C 5 'getSnaptubeHomePageUrl|DEFAULT_OFFICIAL_URL|snaptube_home_page_url|official_website|onlineConfig' \
    "$WORK_DIR"/smali*/com/wandoujia/base/config/GlobalConfig.smali 2>/dev/null | head -160 || true
  echo "=== End force-upgrade screen wiring ==="
} | tee force_update_flow_diagnostic.txt

# PhoenixApplication diagnostic: inspect untouched Apktool output and rename scripts before any patch scripts run.
AUDIT_FILE="$WORK_DIR/PhoenixApplication_class_audit.txt"
{
  echo "===== 1) ACTUAL CLASS DEFINITION: grep -r \".class.*PhoenixApplication\" apk_work/ --include=\"*.smali\" ====="
  grep -r -E "\.class.*PhoenixApplication" "$WORK_DIR"/ --include="*.smali" || echo "(no matches)"
  echo "===== 2) MANIFEST REFERENCES: grep -r \"PhoenixApplication\" apk_work/AndroidManifest.xml ====="
  grep -n "PhoenixApplication" "$WORK_DIR/AndroidManifest.xml" || echo "(no matches)"
  echo "===== 3) RENAME SCRIPT REFERENCES: grep -r \"PhoenixApplication\" scripts/ ====="
  grep -r -n "PhoenixApplication" scripts/ || echo "(no matches)"
  echo "===== 4) ALL PRE-PATCH REFERENCES IN DECOMPILED SMALI/XML ====="
  grep -r -n "PhoenixApplication" "$WORK_DIR"/ --include="*.smali" --include="*.xml" || echo "(no matches)"
  echo "===== END PhoenixApplication CLASS AUDIT ====="
} | tee "$AUDIT_FILE"

# Customer identity and brand pass. Ad-network IDs and third-party SDK identifiers remain untouched.
# Updater integration and Firebase customer configuration are applied in their dedicated steps.
python3 scripts/set-customer-package.py "$WORK_DIR"

# Replace Lark Player cross-promotion entries with the SnapDragon release identity.
# The package name is read from the already-rewritten manifest, not guessed.
python3 - "$WORK_DIR" <<'PY'
import copy
import json
import pathlib
import re
import sys

root = pathlib.Path(sys.argv[1])
manifest_text = (root / "AndroidManifest.xml").read_text(encoding="utf-8")
match = re.search(r'<manifest\b[^>]*\bpackage="([^"]+)"', manifest_text)
if not match:
    raise SystemExit("Cannot read application package name from AndroidManifest.xml")
package_name = match.group(1)
if package_name != "com.snapdragon.customer":
    raise SystemExit(f"Unexpected SnapDragon package name: {package_name}")

guide_path = root / "assets" / "ads_guide.json"
if not guide_path.is_file():
    raise SystemExit(f"Missing cross-promotion config: {guide_path}")
guide = json.loads(guide_path.read_text(encoding="utf-8"))
entries = guide.get("data")
if not isinstance(entries, list) or len(entries) < 3:
    raise SystemExit("Unexpected ads_guide.json data structure")
if entries[0].get("name") != "ads_pos_to_ads_guide_map":
    raise SystemExit("ads_pos_to_ads_guide_map is not in the expected first position")
if entries[1].get("name") != "ads_guide_collection":
    raise SystemExit("ads_guide_collection is not in the expected second position")
preserved_sections = copy.deepcopy(entries[:2])

download_url = "https://github.com/snapdragone2027/SnapDragon/releases/latest/download/snapdragon_signed.apk"
icon_url = "https://snapdragon.bbtt77290.workers.dev/icon.png"
updated = 0
for entry in entries[2:]:
    value = entry.get("value")
    if not isinstance(value, dict) or "app_identity" not in value:
        continue
    value["app_identity"] = "snapdragon"
    value["app_name"] = "SnapDragon"
    value["package_name"] = package_name
    value["download_url"] = download_url
    value["icon_url"] = icon_url
    value["app_icon_url"] = icon_url
    value["enabled"] = True
    # Do not carry over Snaptube campaign attribution/referrer data.
    value.pop("gp_referrer", None)
    updated += 1

if updated == 0:
    raise SystemExit("No cross-promotion content entries were updated")
if entries[:2] != preserved_sections:
    raise SystemExit("The ads position map or collection section changed unexpectedly")
for entry in entries[2:]:
    value = entry.get("value")
    if isinstance(value, dict) and "app_identity" in value:
        expected = {
            "app_identity": "snapdragon",
            "app_name": "SnapDragon",
            "package_name": package_name,
            "download_url": download_url,
            "icon_url": icon_url,
            "app_icon_url": icon_url,
            "enabled": True,
        }
        for key, expected_value in expected.items():
            if value.get(key) != expected_value:
                raise SystemExit(f"Cross-promotion verification failed for {entry.get('name')}: {key}")
        if "gp_referrer" in value:
            raise SystemExit(f"Legacy gp_referrer remains in {entry.get('name')}")

guide_path.write_text(json.dumps(guide, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(f"SnapDragon cross-promotion entries updated and verified: {updated}")
print(f"Cross-promotion package name from manifest: {package_name}")
PY

python3 - "$WORK_DIR" "$NEW_NAME" <<'PY'
import pathlib, re, sys
root = pathlib.Path(sys.argv[1])
label = sys.argv[2]
manifest = root / "AndroidManifest.xml"
if not manifest.is_file():
    raise SystemExit("AndroidManifest.xml missing")
for p in root.glob("res/**/strings.xml"):
    source = p.read_text(encoding="utf-8")
    for key in ("app_name", "appName", "application_name", "launcher_name", "app_label"):
        source = re.sub(
            r'(<string name="' + re.escape(key) + r'"[^>]*>)[^<]*(</string>)',
            lambda m: m.group(1) + label + m.group(2), source
        )
    p.write_text(source, encoding="utf-8")
source = manifest.read_text(encoding="utf-8")
source = re.sub(
    r'(android:label=")(?!@string/)[^"]*(")',
    lambda m: m.group(1) + label + m.group(2), source
)
manifest.write_text(source, encoding="utf-8")
print("Customer-facing application label set.")
PY

python3 scripts/rebrand-customer-visible-strings.py "$WORK_DIR"
python3 scripts/apply-customer-brand-assets.py "$WORK_DIR"
python3 scripts/rename-customer-namespace.py "$WORK_DIR"

# DIAG only: capture each YouTube client's configured name, version, and nearby device/User-Agent fields.
# DIAG only: enumerate every ClientConfig enum constant and its constructor data.
# Read-only inspection; does not modify ClientConfig.smali or YouTube.i().
python3 - "$WORK_DIR" <<'PY'
from pathlib import Path
import re
import sys

root = Path(sys.argv[1])
files = sorted(root.glob("smali*/com/snaptube/extractor/pluginlib/youtube/ClientConfig.smali"))
if len(files) != 1:
    raise SystemExit(
        f"Expected 1 ClientConfig.smali, found {len(files)}: "
        + ", ".join(str(path) for path in files)
    )

path = files[0]
smali_text = path.read_text(encoding="utf-8")
print("===== CLIENTCONFIG ENUM CLIENTS DIAGNOSTIC =====")
print(f"File: {path}")
print(f"Lines: {len(smali_text.splitlines())}")
print(f"Size: {len(smali_text.encode('utf-8'))} bytes")

print("\n===== CONSTRUCTOR SIGNATURES =====")
constructors = re.findall(r"(?m)^\.method[^\n]*<init>[^\n]*$", smali_text)
if not constructors:
    print("[WARN] No constructor signatures found.")
else:
    for signature in constructors:
        print(signature)

print("\n===== ALL ENUM FIELDS (31 expected) =====")
enum_pattern = (
    r"(?m)^\.field public static final enum (\w+):"
    r"Lcom/snaptube/extractor/pluginlib/youtube/ClientConfig;"
)
enum_fields = re.findall(enum_pattern, smali_text)
for index, name in enumerate(enum_fields, 1):
    print(f"{index}. {name}")
print(f"ENUM_FIELD_COUNT={len(enum_fields)}")
if len(enum_fields) != 31:
    print(f"[WARN] Expected 31 enum fields; found {len(enum_fields)}.")

print("\n===== ALL 31 CLIENTS: ENUM FIELD + EVERY CONSTRUCTOR STRING =====")
clinit_match = re.search(
    r"(?ms)^\.method static constructor <clinit>\(\)V.*?^\.end method\s*$",
    smali_text,
)
if not clinit_match:
    raise SystemExit("ClientConfig <clinit>()V not found")

clinit_lines = clinit_match.group(0).splitlines()
print(f"CLINIT_TOTAL_LINES={len(clinit_lines)}")

# Pair each enum allocation with its sput-object field and retain every string.
client_blocks = []
for index, line in enumerate(clinit_lines):
    if not re.search(
        r"\bnew-instance\s+v\d+,\s+Lcom/snaptube/extractor/pluginlib/youtube/ClientConfig;",
        line,
    ):
        continue

    field_name = None
    end_index = None
    for cursor in range(index + 1, len(clinit_lines)):
        store = re.search(
            r"\bsput-object\s+v\d+,\s+Lcom/snaptube/extractor/pluginlib/youtube/ClientConfig;->(\w+):",
            clinit_lines[cursor],
        )
        if store:
            field_name = store.group(1)
            end_index = cursor
            break
        if re.search(
            r"\bnew-instance\s+v\d+,\s+Lcom/snaptube/extractor/pluginlib/youtube/ClientConfig;",
            clinit_lines[cursor],
        ):
            break

    if field_name is None or end_index is None:
        continue

    block = clinit_lines[index:end_index + 1]
    strings = []
    for block_line in block:
        match = re.search(
            r'\bconst-string(?:/jumbo)?\s+(v\d+),\s+"([^"]*)"',
            block_line,
        )
        if match:
            strings.append({
                "register": match.group(1),
                "value": match.group(2),
                "instruction": block_line.strip(),
            })

    constructor_calls = [
        item.strip() for item in block
        if "-><init>(" in item and "ClientConfig;" in item
    ]
    client_blocks.append({
        "field": field_name,
        "strings": strings,
        "constructors": constructor_calls,
        "start_line": index + 1,
        "end_line": end_index + 1,
    })

print(f"CLIENT_BLOCK_COUNT={len(client_blocks)}")
for number, client in enumerate(client_blocks, 1):
    print(f"\n[{number:02d}] ENUM={client['field']} CLINIT_LINES={client['start_line']}-{client['end_line']}")
    print(f"CONSTRUCTOR_CALLS={client['constructors']}")
    print(f"CONST_STRING_COUNT={len(client['strings'])}")
    for string_index, item in enumerate(client["strings"], 1):
        print(f"  STRING_{string_index}: register={item['register']} value={item['value']!r} instruction={item['instruction']}")

print("\n===== ENUM / CLINIT RECONCILIATION =====")
print(f"ENUM_FIELD_COUNT={len(enum_fields)}")
print(f"CLIENT_BLOCK_COUNT={len(client_blocks)}")
block_fields = [client["field"] for client in client_blocks]
missing_from_clinit = [name for name in enum_fields if name not in block_fields]
unexpected_in_clinit = [name for name in block_fields if name not in enum_fields]
print(f"MISSING_FROM_CLINIT={missing_from_clinit}")
print(f"UNEXPECTED_IN_CLINIT={unexpected_in_clinit}")
if len(enum_fields) != 31 or len(client_blocks) != 31 or missing_from_clinit or unexpected_in_clinit:
    print("[WARN] Expected exactly 31 enum fields and 31 matching <clinit> allocations.")
print("===== END CLIENTCONFIG ENUM CLIENTS DIAGNOSTIC =====")
PY

# DIAG only: locate the 22 enum clients whose allocations are outside ClientConfig.<clinit>.
# Search every decoded Smali tree first, then print focused references in the YouTube package.
echo "===== SEARCH FOR MISSING CLIENTS IN ALL SMALI ====="
for client in ANDROID_API ANDROID_CREATOR ANDROID_MUSIC_API ANDROID_PRODUCER ANDROID_TESTSUITE ANDROID_VR ANDROID_VR_UPGRADED DESKTOP IOS_API IOS_CREATOR IOS_MUSIC MWEB ONESIE_ANDROID_API ONESIE_ANDROID_X86 ONESIE_MWEB ONESIE_TV_API REEL_API_ANDROID TV_API TV_DOWNGRADED TV_SIMPLY VISIONOS WEB_SAFARI; do
  echo "--- $client ---"
  grep -rln "$client" "$WORK_DIR"/smali*/ 2>/dev/null | head -5
done
echo "===== END ====="

echo "===== DETAILS FOR EACH MISSING CLIENT ====="
for client in ANDROID_API ANDROID_CREATOR ANDROID_MUSIC_API ANDROID_PRODUCER ANDROID_TESTSUITE ANDROID_VR ANDROID_VR_UPGRADED DESKTOP IOS_API IOS_CREATOR IOS_MUSIC MWEB ONESIE_ANDROID_API ONESIE_ANDROID_X86 ONESIE_MWEB ONESIE_TV_API REEL_API_ANDROID TV_API TV_DOWNGRADED TV_SIMPLY VISIONOS WEB_SAFARI; do
  echo "===== CLIENT: $client ====="
  grep -rn "$client" "$WORK_DIR"/smali*/com/snaptube/extractor/pluginlib/youtube/ 2>/dev/null | head -10
done
echo "===== END ====="

# Diagnose YouTube method signatures immediately before the i() matcher.
echo "===== YOUTUBE ALL METHODS ====="
grep -n '^\.method' "$WORK_DIR"/smali*/com/snaptube/extractor/pluginlib/sites/Youtube.smali 2>/dev/null > "$TMP_DIR/yt_methods.txt" || true
head -60 "$TMP_DIR/yt_methods.txt"
echo "===== END YOUTUBE ALL METHODS ====="

echo "===== CLIENTCONFIG ACTUAL FIELDS ====="
grep -n '\.field public static final.*ClientConfig;' \
  "$WORK_DIR"/smali*/com/snaptube/extractor/pluginlib/youtube/ClientConfig.smali 2>/dev/null || true
echo "===== END CLIENTCONFIG ACTUAL FIELDS DIAG ====="

# Build the available YouTube fallback chain dynamically from ClientConfig enum fields.
# Run after customer namespace migration; the extractor namespace is intentionally unchanged.
python3 - "$WORK_DIR" <<'PY'
from pathlib import Path
import re
import sys

root = Path(sys.argv[1])
youtube_files = sorted(root.glob("smali*/**/Youtube.smali"))
youtube_files = [
    path for path in youtube_files
    if path.as_posix().endswith(
        "/com/snaptube/extractor/pluginlib/sites/Youtube.smali"
    )
]
if len(youtube_files) != 1:
    raise SystemExit(
        "YouTube selector safety check failed: expected exactly one "
        f"Youtube.smali, found {len(youtube_files)}: {youtube_files}"
    )

client_config_files = sorted(
    root.glob("smali*/com/snaptube/extractor/pluginlib/youtube/ClientConfig.smali")
)
if len(client_config_files) != 1:
    raise SystemExit(
        f"Expected exactly one ClientConfig.smali, found {len(client_config_files)}: "
        f"{client_config_files}"
    )
client_config_path = client_config_files[0]
client_config_source = client_config_path.read_text(encoding="utf-8")

available_clients = re.findall(
    r"\.field public static final enum (\w+):Lcom/snaptube/extractor/pluginlib/youtube/ClientConfig;",
    client_config_source
)
print(f"Available clients ({len(available_clients)}): {available_clients}")

preferred_clients = [
    "ANDROID_VR_UPGRADED",
    "ANDROID_API",
    "IOS_API",
]

missing_clients = [client for client in preferred_clients if client not in available_clients]
if missing_clients:
    raise SystemExit(f"Required YouTube clients are missing: {missing_clients}")

final_clients = preferred_clients
print(f"Final clients to patch ({len(final_clients)}): {final_clients}")

if len(final_clients) != 3:
    raise SystemExit(f"YouTube selector validation failed: expected exactly 3 clients, got {len(final_clients)}")

target = youtube_files[0]
source = target.read_text(encoding="utf-8")
pattern = re.compile(
    r"(?ms)^(?P<header>\.method\s+public(?:\s+final)?\s+i\("
    r"Lcom/snaptube/extractor/pluginlib/models/PageContext;"
    r"\)Ljava/util/LinkedList;)\s*\n"
    r".*?^\.end method\s*$"
)
matches = list(pattern.finditer(source))
if len(matches) != 1:
    raise SystemExit(
        "YouTube selector safety check failed: expected exactly one "
        f"public i(PageContext) returning LinkedList, found {len(matches)}"
    )

header = matches[0].group("header")
lines = [
    header,
    "    .locals 2",
    "",
    "    new-instance v0, Ljava/util/LinkedList;",
    "    invoke-direct {v0}, Ljava/util/LinkedList;-><init>()V",
    "",
]
for client in final_clients:
    lines.append(
        "    sget-object v1, "
        "Lcom/snaptube/extractor/pluginlib/youtube/ClientConfig;->"
        f"{client}:Lcom/snaptube/extractor/pluginlib/youtube/ClientConfig;"
    )
    lines.append(
        "    invoke-virtual {v0, v1}, "
        "Ljava/util/LinkedList;->add(Ljava/lang/Object;)Z"
    )
    lines.append("")
lines.extend(["    return-object v0", ".end method"])
replacement = "\n".join(lines)

updated = source[:matches[0].start()] + replacement + source[matches[0].end():]
method_matches = list(pattern.finditer(updated))
if len(method_matches) != 1:
    raise SystemExit("YouTube selector post-patch method could not be uniquely re-read")
method = method_matches[0].group(0)
actual_order = re.findall(
    r"ClientConfig;->(\w+):Lcom/snaptube/extractor/pluginlib/youtube/ClientConfig;",
    method
)
if actual_order != final_clients:
    raise SystemExit(
        "YouTube selector validation failed: generated client order differs "
        f"from selected order: {actual_order} != {final_clients}"
    )
if method.count("Ljava/util/LinkedList;->add(Ljava/lang/Object;)Z") != len(final_clients):
    raise SystemExit("YouTube selector validation failed: LinkedList addition count mismatch")
if not re.search(r"(?m)^\s*\.locals 2\s*$", method):
    raise SystemExit("Register-count validation failed: expected .locals 2")

target.write_text(updated, encoding="utf-8")
print(f"Patched Youtube.i() with {len(final_clients)} clients")
print(f"Final client order verified: {actual_order}")
print(".locals 2; LinkedList additions verified.")
print(f"ClientConfig verified: {client_config_path}")
print(f"Patched file: {target}")
PY

# Diagnostic: inspect the three configured YouTube clients and patched selector.
# DIAG v16: extract constructor strings for every known ClientConfig subclass.
# Diagnostic-only: do not modify client definitions, versions, or selector behavior.
echo "===== EXTRACT ALL 31 CLIENT NAMES + VERSIONS ====="

for client in ANDROID_API ANDROID_CREATOR ANDROID_MUSIC_API ANDROID_PRODUCER ANDROID_TESTSUITE ANDROID_VR ANDROID_VR_UPGRADED DESKTOP IOS_API IOS_CREATOR IOS_MUSIC MWEB ONESIE_ANDROID_API ONESIE_ANDROID_X86 ONESIE_MWEB ONESIE_TV_API REEL_API_ANDROID TV_API TV_DOWNGRADED TV_SIMPLY VISIONOS WEB_SAFARI; do
  echo "--- $client ---"
  CLASSFILE=$(find "$WORK_DIR"/smali*/com/snaptube/extractor/pluginlib/youtube/ -name "ClientConfig\$${client}.smali" 2>/dev/null | head -1)
  if [ -n "$CLASSFILE" ] && [ -f "$CLASSFILE" ]; then
    echo "Found: $CLASSFILE"
    # Print const-strings + invoke-direct <init>
    grep -n 'const-string\|invoke-direct.*<init>' "$CLASSFILE" | head -20
  else
    echo "Subclass file not found"
    # Fallback: grep in ClientConfig.smali
    grep -n -B5 -A20 "ClientConfig;->${client}:" "$WORK_DIR"/smali*/com/snaptube/extractor/pluginlib/youtube/ClientConfig.smali 2>/dev/null | head -40
  fi
done

echo "===== END EXTRACT ALL 31 CLIENT NAMES + VERSIONS ====="

echo "===== YT CLIENT DIAG ====="
while IFS= read -r f; do
  echo "--- $f ---"
  grep -n 'clientName\|TV_EMBEDDED\|TV_API\|ANDROID_VR\|WEB_EMBEDDED' "$f" | head -60 || true
done < <(find "$WORK_DIR" -path '*/com/snaptube/extractor/pluginlib/youtube/ClientConfig.smali' -type f -print)

echo "===== YT SELECTOR DIAG ====="
while IFS= read -r f; do
  echo "--- $f ---"
  grep -n -A 18 -E '^\.method public([[:space:]]+final)? i\(Lcom/snaptube/extractor/pluginlib/models/PageContext;\)Ljava/util/LinkedList;' "$f" || true
done < <(find "$WORK_DIR" -path '*/com/snaptube/extractor/pluginlib/sites/Youtube.smali' -type f -print)
echo "===== END YT CLIENT DIAG ====="

# Install blackboxprotobuf if not available
python3 -m pip install --quiet --user blackboxprotobuf 2>/dev/null || true

# Patch protobuf assets: replace snaptubeapp.com in tab_response_search files
python3 scripts/patch_tab_response.py "$WORK_DIR/assets"

# Repair and strictly validate activity-alias targets after customer namespace migration.
# Resolve aliases only to activities actually declared in the manifest, then require
# every alias to point into the SnapDragon namespace (never the legacy SnapTube namespace).
python3 - "$WORK_DIR/AndroidManifest.xml" <<'PY'
import sys
import xml.etree.ElementTree as ET

path = sys.argv[1]
android = "{http://schemas.android.com/apk/res/android}"
ET.register_namespace("android", "http://schemas.android.com/apk/res/android")
tree = ET.parse(path)
root = tree.getroot()
package = root.get("package", "")

def resolve(name):
    if not name:
        return name
    if name.startswith("."):
        return package + name
    if "." not in name:
        return package + "." + name
    return name

activities = set()
aliases = []
for node in root.iter():
    tag = node.tag.rsplit("}", 1)[-1]
    if tag == "activity":
        activities.add(resolve(node.get(android + "name")))
    elif tag == "activity-alias":
        aliases.append(node)

repaired = []
for alias in aliases:
    original = alias.get(android + "targetActivity")
    target = resolve(original)
    if target not in activities:
        simple_name = target.rsplit(".", 1)[-1]
        candidates = sorted(
            item for item in activities
            if item.rsplit(".", 1)[-1] == simple_name
            and item.startswith("com.snapdragon.")
        )
        if len(candidates) != 1:
            raise SystemExit(
                "Cannot safely resolve SnapDragon activity-alias target "
                + str(original) + "; matching declared SnapDragon activities: "
                + repr(candidates)
            )
        target = candidates[0]
        alias.set(android + "targetActivity", target)
        repaired.append((original, target))

# Final invariant: every alias resolves to a declared activity in SnapDragon's
# namespace; no alias may retain the old com.snaptube.premium application namespace.
validated = 0
for alias in aliases:
    target = resolve(alias.get(android + "targetActivity"))
    if target not in activities:
        raise SystemExit("activity-alias target is not a declared activity: " + str(target))
    if target.startswith("com.snaptube.") or target.startswith("com.snaptube/"):
        raise SystemExit("Legacy SnapTube activity-alias target remains: " + target)
    if not target.startswith("com.snapdragon."):
        raise SystemExit("activity-alias target is outside the SnapDragon namespace: " + target)
    validated += 1

tree.write(path, encoding="utf-8", xml_declaration=True)
for old, new in repaired:
    print("Repaired activity-alias target:", old, "->", new)
print("SnapDragon activity-alias validation passed:", validated, "aliases checked.")
PY
python3 scripts/rename-customer-modules.py "$WORK_DIR"
# Migrate all bundled com.snaptube class descriptors/references first, preserving
# their physical Smali directories and filenames.
mkdir -p reports
python3 scripts/rename-remaining-snapdragon-namespace.py "$WORK_DIR" reports/namespace-rename-map.txt
# Then rename SnapTube-branded class descriptors and references within all
# first-party SnapDragon namespaces plus the app-owned Phoenix logger wrapper.
python3 scripts/rename-first-party-snapdragon-classes.py "$WORK_DIR"

# Neutralize SnapTube force-upgrade: ForceUpdateActivity must never be opened.
python3 scripts/patch-force-upgrade.py "$WORK_DIR"

# Keep the original on-device SnapTube extraction and direct-download flow from the base APK.

# Align PhoenixApplication and any remaining customer manifest references with the renamed namespace.
sed -i 's/com\.snapdragon\.premium\.app\.PhoenixApplication/com.snapdragon.customer.app.PhoenixApplication/g' "$WORK_DIR/AndroidManifest.xml"
sed -i 's/com\.snapdragon\.premium/com.snapdragon.customer/g' "$WORK_DIR/AndroidManifest.xml"
# Repair legacy customer namespace references throughout navigation and other resource XML files.
find "$WORK_DIR/res" -name "*.xml" -exec sed -i 's/com\.snapdragon\.premium/com.snapdragon.customer/g' {} \;
find "$WORK_DIR" -name "*.xml" -exec sed -i 's/com\.snapdragon\.premium/com.snapdragon.customer/g' {} \;
python3 scripts/set-customer-firebase.py "$WORK_DIR"
python3 scripts/integrate-github-updater.py "$WORK_DIR"

# Keep APK versionCode aligned with the numeric GitHub release tag.
if [ -n "${SNAPDRAGON_VERSION_CODE:-}" ]; then
  python3 scripts/set-customer-version.py "$WORK_DIR" "$SNAPDRAGON_VERSION_CODE" "${SNAPDRAGON_VERSION_NAME:-$SNAPDRAGON_VERSION_CODE}"
else
  echo "No release version supplied; preserving original APK version metadata for validation build."
fi

# SnapDragon uses the current adapter contract regardless of its independent release versionCode.
# Print the exact factory method before and after the compatibility patch for run-level diagnosis.
python3 - "$WORK_DIR" <<'PY'
from pathlib import Path
import re
import sys

root = Path(sys.argv[1])
files = sorted(root.glob("smali*/com/snaptube/dataadapter/plugin/YouTubeDataAdapterProxy$Factory.smali"))
if len(files) != 1:
    raise SystemExit("Factory diagnostic expected one class; found " + str(len(files)))
source = files[0].read_text(encoding="utf-8")
matches = list(re.finditer(r"(?m)^\.method public static create\([^\n]*$", source))
if len(matches) != 1:
    raise SystemExit("Factory diagnostic expected one create method; found " + str(len(matches)))
start = matches[0].start()
tail = source[matches[0].end():]
end_match = re.search(r"(?m)^\.end method\s*$", tail)
if not end_match:
    raise SystemExit("Factory diagnostic found unterminated create method")
print("=== YouTubeDataAdapterProxy$Factory.create BEFORE PATCH ===")
print(source[start:matches[0].end() + end_match.end()])
PY
# TEMP DIAG: print the real adapter class/interface declarations before changing Proxy interfaces.
python3 - "$WORK_DIR" <<'PY'
from pathlib import Path
import sys

root = Path(sys.argv[1])
wanted = {"YouTubeDataAdapterCompat.smali", "YouTubeDataAdapter.smali"}
found = set()
for path in sorted(root.glob("smali*/**/*.smali")):
    if path.name not in wanted:
        continue
    found.add(path.name)
    print(f"===== TEMP DIAG: {path.relative_to(root)} =====")
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    declarations = [
        line for line in lines
        if line.lstrip().startswith((".class ", ".super ", ".implements "))
    ]
    if declarations:
        for line in declarations:
            print(line)
    else:
        print("[WARN] No .class/.super/.implements declarations found.")
    print(f"===== END TEMP DIAG: {path.name} =====")
for name in sorted(wanted - found):
    print(f"[WARN] TEMP DIAG could not find {name} in decoded Smali trees.")
PY

python3 scripts/patch-youtube-adapter-version-compat.py "$WORK_DIR"

# Print and validate the complete factory method after the compatibility patch.
python3 - "$WORK_DIR" <<'PY'
from pathlib import Path
import re
import re as _re
import sys

root = Path(sys.argv[1])
files = sorted(root.glob("smali*/com/snaptube/dataadapter/plugin/YouTubeDataAdapterProxy$Factory.smali"))
if len(files) != 1:
    raise SystemExit("Factory post-patch diagnostic expected one class; found " + str(len(files)))
source = files[0].read_text(encoding="utf-8")
matches = list(re.finditer(r"(?m)^\.method public static create\([^\n]*$", source))
if len(matches) != 1:
    raise SystemExit("Factory post-patch diagnostic expected one create method; found " + str(len(matches)))
tail = source[matches[0].end():]
end_match = re.search(r"(?m)^\.end method\s*$", tail)
if not end_match:
    raise SystemExit("Factory post-patch diagnostic found unterminated create method")
method = source[matches[0].start():matches[0].end() + end_match.end()]
print("=== YouTubeDataAdapterProxy$Factory.create AFTER PATCH ===")
print(method)
cond_match = _re.search(r"\n\s*:cond_1\s*\n", method)
if not cond_match:
    raise SystemExit("Standalone :cond_1 label not found")
cond = cond_match.start()

fall_through = method[:cond]
legacy_section = method[cond:]

compat = fall_through.find("Lcom/snapdragon/dataadapter/IYouTubeDataAdapterCompat;")
legacy_in_fallthrough = fall_through.find("Lcom/snapdragon/dataadapter/IYouTubeDataAdapter;")

if compat < 0:
    raise SystemExit("Compat interface not found in fall-through")
if legacy_in_fallthrough < 0:
    raise SystemExit("Legacy interface not found in fall-through (new proxy must declare both)")
if not (compat < legacy_in_fallthrough):
    raise SystemExit("Compat must come before legacy in proxy interface array")

if "Lcom/snapdragon/dataadapter/youtube/YouTubeDataAdapter;" not in legacy_section:
    raise SystemExit("Original legacy YouTubeDataAdapter class missing in :cond_1")
if "Lcom/snapdragon/dataadapter/IYouTubeDataAdapter;" not in legacy_section:
    raise SystemExit("Original legacy IYouTubeDataAdapter proxy missing in :cond_1")
if "Ljava/lang/reflect/Proxy;->newProxyInstance(" not in legacy_section:
    raise SystemExit("Original legacy newProxyInstance missing in :cond_1")

print("Factory routing verified: Compat path declares both interfaces; legacy :cond_1 preserved.")
PY

# Redirect SnapTube/TheJeu backend hosts to the SnapDragon Cloudflare Worker.
# The patch file is a sed program; apply only to decoded Smali and XML files.
SERVER_REDIRECT_PATCH="$(dirname "$0")/SNAPDRAGON_SERVER_REDIRECT.patch"
test -s "$SERVER_REDIRECT_PATCH" || { echo "Missing server redirect patch: $SERVER_REDIRECT_PATCH" >&2; exit 1; }
find "$WORK_DIR" -type f \( -name '*.smali' -o -name '*.xml' \) -print0 \
  | xargs -0 -r sed -E -i -f "$SERVER_REDIRECT_PATCH"
if grep -r -n -E 'staging[.]api[.]snaptube[.]app|api[.]thejeu[.]com|online-config[.]thejeu[.]com|push[.]thejeu[.]com|upgrade[.]thejeu[.]com' "$WORK_DIR" \
  --include='*.smali' --include='*.xml'; then
  echo "Legacy backend host remains after server redirect patch." >&2
  exit 1
fi
echo "SnapDragon server URL redirects applied to Smali/XML."

# P0: redirect the six retired SnapTube backend/web hostnames to the SnapDragon Worker.
# Keep the original URL paths intact; the Worker owns the matching route handlers.
sed -i 's|a\.gdfsnt\.com|snapdragon.bbtt77290.workers.dev|g' apk_work/smali*/o/w89.smali
sed -i 's|debuger\.snaptube\.app|snapdragon.bbtt77290.workers.dev|g' apk_work/smali*/o/w89.smali
sed -i 's|dl-master\.snaptube\.app|snapdragon.bbtt77290.workers.dev|g' apk_work/smali*/com/snapdragon/customer/share/view/b.smali apk_work/smali*/com/snapdragon/customer/share/view/c.smali apk_work/smali*/o/tqa.smali
sed -i 's|dl-st\.mb-cdn\.com|snapdragon.bbtt77290.workers.dev|g' apk_work/smali*/com/snapdragon/customer/utils/AppCoordinatorUtil.smali
sed -i 's|www\.snaptubeapp\.com|snapdragon.bbtt77290.workers.dev|g' apk_work/smali*/com/snapdragon/customer/activity/DeepLinkActivity.smali apk_work/smali*/com/snapdragon/customer/fragment/WebViewFragment.smali apk_work/smali*/o/jm1.smali
sed -i 's|snaptubeapp\.com|snapdragon.bbtt77290.workers.dev|g' apk_work/smali*/com/snapdragon/customer/activity/LandingActivity.smali apk_work/smali*/com/snapdragon/customer/*/YtbPlaylistTabFragment.smali apk_work/smali*/com/snapdragon/customer/fragment/VideoWebViewFragment.smali

# [publish] P0 follow-up: catch every remaining occurrence of these same two hosts,
# including additional Smali call sites and manifest deep-link declarations.
# Replace www first so it cannot become www.snapdragon... after the root replacement.
python3 - "$WORK_DIR" <<'PY'
from pathlib import Path
import sys

root = Path(sys.argv[1])
replacements = (
    ("www.snaptubeapp.com", "snapdragon.bbtt77290.workers.dev"),
    ("snaptubeapp.com", "snapdragon.bbtt77290.workers.dev"),
)
changed_files = set()
counts = {old: 0 for old, _ in replacements}
for path in root.rglob("*"):
    if not path.is_file() or path.suffix.lower() not in {".smali", ".xml", ".json"}:
        continue
    try:
        source = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        continue
    updated = source
    for old, new in replacements:
        count = updated.count(old)
        if count:
            counts[old] += count
            updated = updated.replace(old, new)
    if updated != source:
        path.write_text(updated, encoding="utf-8")
        changed_files.add(path)
print("SnapTube app-domain follow-up replacements:")
for host, count in counts.items():
    print(f"  {host}: {count}")
print(f"  files changed: {len(changed_files)}")
for path in sorted(changed_files):
    print(f"  {path.relative_to(root)}")
PY

# Hard gate: none of the six retired hostnames may survive anywhere in decoded sources.
RETIRED_HOSTS='a[.]gdfsnt[.]com|debuger[.]snaptube[.]app|dl-master[.]snaptube[.]app|dl-st[.]mb-cdn[.]com|www[.]snaptubeapp[.]com|(^|[^[:alnum:]_.])snaptubeapp[.]com'
if grep -r -n -E "$RETIRED_HOSTS" "$WORK_DIR" --include='*.smali' --include='*.xml' --include='*.json'; then
  echo "One or more retired SnapTube hosts remain after P0 redirects." >&2
  exit 1
fi
echo "P0 host redirect audit passed: all six retired domains are absent from decoded Smali/XML/JSON."

# Redirect only the audited Pangle and InMobi SDK hosts in their exact decoded Smali files.
PANGLE_FILE="$WORK_DIR/smali_classes3/com/pgl/ssdk/l0.smali"
INMOBI_FILE="$WORK_DIR/smali_classes3/com/inmobi/media/core/config/models/AdConfig.smali"
test -s "$PANGLE_FILE" || { echo "Missing expected Pangle endpoint class: $PANGLE_FILE" >&2; exit 1; }
test -s "$INMOBI_FILE" || { echo "Missing expected InMobi endpoint class: $INMOBI_FILE" >&2; exit 1; }
sed -i 's|https://ssdk-va\.pangle\.io|https://snapdragon.bbtt77290.workers.dev|g; s|https://ssdk-sg\.pangle\.io|https://snapdragon.bbtt77290.workers.dev|g' "$PANGLE_FILE"
sed -i 's|https://ads\.inmobi\.com|https://snapdragon.bbtt77290.workers.dev|g' "$INMOBI_FILE"
if grep -n -E 'ssdk-(va|sg)\.pangle\.io|ads\.inmobi\.com' "$PANGLE_FILE" "$INMOBI_FILE"; then
  echo "Pangle/InMobi SDK hosts remain after targeted redirects." >&2
  exit 1
fi
echo "Targeted Pangle and InMobi SDK host redirects applied to exactly two Smali files."
# [publish] Rebuild isolated Pangle/InMobi no-fill redirect validation.


# Retired third-party SDKs are pruned by the reachability-based class cleanup above.
# Do not rewrite their hostnames to localhost or route vendor SDK calls to the Worker.

# Pre-build integrity checks: package metadata, class descriptors, and file locations.
python3 - "$WORK_DIR" <<'PY'
from pathlib import Path
import re, sys
root = Path(sys.argv[1])
manifest = (root / "AndroidManifest.xml").read_text(encoding="utf-8")
if 'package="com.snapdragon.customer"' not in manifest:
    raise SystemExit("Manifest application ID mismatch")
if "com.snaptube.premium" in manifest or "com/snaptube/premium" in manifest:
    raise SystemExit("Legacy package reference remains in manifest")
smali_trees = sorted(root.glob("smali*"))
if not smali_trees:
    raise SystemExit("No Smali trees found")
classes = 0
for tree in smali_trees:
    for p in tree.rglob("*.smali"):
        data = p.read_text(encoding="utf-8")
        if "com/snaptube/premium" in data or "com.snaptube.premium" in data:
            raise SystemExit(f"Legacy namespace remains in {p}")
        declared = re.search(r"(?m)^\.class\s+[^\n]*?\s(L[^;]+;)", data)
        if declared:
            classes += 1
        rel = p.relative_to(tree).with_suffix("").as_posix()
        if rel.startswith("com/snapdragon/customer/") and declared:
            expected = "L" + rel + ";"
            # Intentional: class descriptor branding changes, while the physical
            # Smali path/filename remains exactly as in the original decoded APK.
            allowed = expected.replace("Snaptube", "SnapDragon").replace("SnapTube", "SnapDragon")
            if declared.group(1) not in (expected, allowed):
                raise SystemExit(f"Unexpected class/path mismatch: {p} -> {declared.group(1)}")
            if "Snaptube" in declared.group(1) or "SnapTube" in declared.group(1):
                raise SystemExit(f"First-party legacy class name remains: {p}")
if classes == 0:
    raise SystemExit("No Smali classes found")
print(f"Pre-build checks passed: {classes} Smali classes scanned across {len(smali_trees)} dex trees.")
PY

# Replace the original SnapTube official-site fallback URL after namespace migration.
# Search all decoded Smali/XML paths because GlobalConfig may live outside app namespaces.
python3 - "$WORK_DIR" <<'PY'
from pathlib import Path
import sys
root = Path(sys.argv[1])
old = "https://www.snaptube.com"
new = "https://snapdragon.bbtt77290.workers.dev"
changed = []
for base in (root / "smali_classes1", root / "smali_classes2", root / "smali_classes3",
             root / "smali_classes4", root / "smali_classes5", root / "smali_classes6",
             root / "smali_classes7", root / "smali_classes8", root / "smali_classes9",
             root / "smali"):
    if not base.exists():
        continue
    for path in base.rglob("*.smali"):
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        if old in text:
            path.write_text(text.replace(old, new), encoding="utf-8")
            changed.append(str(path))
if changed:
    print("Replaced SnapTube official URL in:")
    for path in changed:
        print(path)
else:
    print("No literal SnapTube official URL remained in Smali after prior patches.")
PY

if [ -n "${SNAPDRAGON_AAPT2:-}" ]; then
  test -x "$SNAPDRAGON_AAPT2" || { echo "AAPT2 is not executable: $SNAPDRAGON_AAPT2" >&2; exit 1; }
  run_apktool b --use-aapt2 -a "$SNAPDRAGON_AAPT2" "$WORK_DIR" -o "$OUT_APK"
else
  run_apktool b "$WORK_DIR" -o "$OUT_APK"
fi
bash scripts/inject-github-updater-dex.sh "$OUT_APK"
bash scripts/inject-snapdragon-ads-dex.sh "$OUT_APK"
test -s "$OUT_APK"
unzip -t "$OUT_APK" >/dev/null
echo "Built unsigned SnapDragon customer APK: $OUT_APK"

# Worker no-fill routes deployed and available for the redirected SDK hosts.