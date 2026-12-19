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

# v32: install the complete BotGuard bridge, JavaScript instrumentation, and app-specific log.
python3 - "$WORK_DIR" <<'PY'
from pathlib import Path
import json
import re
import sys

root = Path(sys.argv[1])
files = sorted(root.glob("smali*/com/snaptube/extractor/pluginlib/youtube/potoken/PoTokenWebView.smali"))
if len(files) != 1:
    raise SystemExit(f"Expected exactly one PoTokenWebView.smali, found {len(files)}")

target = files[0]
source = target.read_text(encoding="utf-8")
descriptor = "Lcom/snaptube/extractor/pluginlib/youtube/potoken/PoTokenWebView;"
print(f"v32 target: {target} ({len(source)} chars)")

# 1) Decode the real HTML constant, then re-encode it as a valid Smali string.
literal_re = re.compile(r'(?m)^(?P<prefix>[ \t]*const-string(?:/jumbo)?[ \t]+\w+,[ \t]*)(?P<literal>"(?:\\.|[^"\\])*")[ \t]*$')
html_matches = []
for candidate in literal_re.finditer(source):
    try:
        decoded = json.loads(candidate.group("literal"))
    except (TypeError, ValueError):
        continue
    lowered = decoded.lower()
    if "<html" in lowered and "<head" in lowered:
        html_matches.append(candidate)

if len(html_matches) != 1:
    raise SystemExit(f"Expected exactly one BotGuard HTML const-string, found {len(html_matches)}")

html_match = html_matches[0]
html = json.loads(html_match.group("literal"))
if "window.__SD_POTOKEN_DIAG_V32__" not in html:
    wrapper = r'''<script>
(function(){
  function log(s){try{PoTokenWebView.onJsLog(String(s));}catch(e){}}
  function fetchLog(u,s,b){try{PoTokenWebView.onJsFetch(String(u),Number(s)||0,String(b).substring(0,8000));}catch(e){}}
  function errorLog(s){try{PoTokenWebView.onJsError(String(s));}catch(e){}}
  try {
    var originalFetch=window.fetch;
    if(originalFetch) window.fetch=function(){
      var a=arguments, u=a[0]?(a[0].url||a[0]):"";
      return originalFetch.apply(this,a).then(function(r){
        try{r.clone().text().then(function(b){fetchLog(u,r.status,b);},function(e){errorLog("fetch body: "+e);});}
        catch(e){errorLog("fetch clone: "+e);}
        return r;
      },function(e){errorLog("fetch reject: "+e);throw e;});
    };
  } catch(e){errorLog("fetch wrapper: "+e);}
  try {
    var OriginalXHR=window.XMLHttpRequest;
    if(OriginalXHR){
      var WrappedXHR=function(){
        var x=new OriginalXHR(), open=x.open, send=x.send, url="";
        x.open=function(m,u){url=String(u);return open.apply(x,arguments);};
        x.send=function(){
          try{x.addEventListener("loadend",function(){
            var body="";try{body=x.responseText||"";}catch(e){body="[responseText unavailable: "+e+"]";}
            fetchLog(url,x.status,body);
          });}catch(e){errorLog("XHR listener: "+e);}
          return send.apply(x,arguments);
        };
        return x;
      };
      WrappedXHR.prototype=OriginalXHR.prototype;
      window.XMLHttpRequest=WrappedXHR;
    }
  } catch(e){errorLog("XHR wrapper: "+e);}
  try {
    var beacon=navigator.sendBeacon;
    if(beacon) navigator.sendBeacon=function(u,d){
      log("BEACON "+u+" "+(d?String(d).substring(0,800):""));
      return beacon.apply(navigator,arguments);
    };
  } catch(e){errorLog("sendBeacon wrapper: "+e);}
  try {
    var oldLog=console.log;
    console.log=function(){
      try{log("CONSOLE "+Array.prototype.join.call(arguments," "));}catch(e){}
      if(oldLog)return oldLog.apply(console,arguments);
    };
  } catch(e){errorLog("console wrapper: "+e);}
  try {
    var NativeFunction=window.Function;
    window.Function=function(){
      log("NEW_FUNCTION len="+(arguments[0]?String(arguments[0]).length:0));
      return NativeFunction.apply(this,arguments);
    };
    window.Function.prototype=NativeFunction.prototype;
  } catch(e){errorLog("Function wrapper: "+e);}
  window.onerror=function(m,u,l,c){errorLog("ERR "+m+" @ "+u+":"+l+":"+c);return false;};
  window.onunhandledrejection=function(e){errorLog("REJECT "+(e&&e.reason?String(e.reason):"unknown"));};
  window.__SD_POTOKEN_DIAG_V32__=true;
  log("V32_WRAPPER_READY");
})();
</script>'''
    head = re.search(r"<head\b[^>]*>", html, re.IGNORECASE)
    if not head:
        raise SystemExit("BotGuard HTML has no <head> element; refusing unsafe wrapper insertion")
    html = html[:head.end()] + wrapper + html[head.end():]
    encoded = json.dumps(html, ensure_ascii=True)
    source = source[:html_match.start("literal")] + encoded + source[html_match.end("literal"):]
    print("1. HTML wrapper installed: fetch + XHR + sendBeacon + console + Function + JS errors")
else:
    print("1. HTML wrapper already present; preserved")

# 2) Add a single safe JavaScript bridge registration at the actual WebView setup call.
bridge_already_registered = bool(re.search(
    r'const-string\s+\w+,\s*"PoTokenWebView"[\s\S]{0,500}?addJavascriptInterface',
    source
))
if not bridge_already_registered:
    setup_re = re.compile(
        r'(?m)^(?P<indent>[ \t]*)invoke-virtual(?:/range)?[ \t]+\{(?P<args>[^}]+)\},[ \t]*'
        r'(?P<owner>L[^;]+;)->set(?:WebView|WebChrome)Client\('
    )
    setup_matches = list(setup_re.finditer(source))
    if not setup_matches:
        raise SystemExit("Cannot locate WebView setWebViewClient/setWebChromeClient call for bridge registration")
    setup = setup_matches[0]
    method_start = source.rfind(".method ", 0, setup.start())
    method_end_match = re.search(r"(?m)^\.end method\s*$", source[setup.end():])
    if method_start < 0 or method_end_match is None:
        raise SystemExit("Cannot identify complete WebView setup method")
    method_end = setup.end() + method_end_match.end()
    method = source[method_start:method_end]
    header = method[:method.find("\n")]
    if re.search(r"\bstatic\b", header):
        raise SystemExit("WebView setup method is static; cannot safely register this as the JS bridge")
    directive = re.search(r"(?m)^\s*\.(locals|registers)\s+(\d+)\s*$", method)
    if not directive:
        raise SystemExit("WebView setup method has no .locals/.registers directive")
    count = int(directive.group(2))
    scratch = f"v{count}"
    method = method[:directive.start(2)] + str(count + 1) + method[directive.end(2):]
    # Re-find the setup call after the directive edit; its character offset may shift.
    local_setup_match = re.search(
        r'(?m)^[ \t]*invoke-virtual(?:/range)?[ \t]+\{([^}]+)\},[ \t]*'
        r'L[^;]+;->set(?:WebView|WebChrome)Client\(',
        method
    )
    if not local_setup_match:
        raise SystemExit("WebView setup invocation disappeared after register allocation")
    local_setup = local_setup_match.start()
    call_end = method.find("\n", local_setup)
    if call_end < 0:
        raise SystemExit("Cannot find end of WebView setup invocation")
    args = local_setup_match.group(1).split(",")
    receiver = args[0].strip()
    injected = (
        "\n" + setup.group("indent") + f"const-string {scratch}, \"PoTokenWebView\"\n"
        + setup.group("indent")
        + f"invoke-virtual {{{receiver}, p0, {scratch}}}, "
        + "Landroid/webkit/WebView;->addJavascriptInterface(Ljava/lang/Object;Ljava/lang/String;)V"
    )
    method = method[:call_end] + injected + method[call_end:]
    source = source[:method_start] + method + source[method_end:]
    print(f"2. JS interface registered after WebView setup ({receiver}, p0, {scratch})")
else:
    print("2. JS interface already registered; preserved")

# 3) Add file logging and the three JavascriptInterface callbacks.
field = ".field private static LOG_FILE:Ljava/io/File;\n"
if "LOG_FILE:Ljava/io/File;" not in source:
    first_method = re.search(r"(?m)^\.method\b", source)
    if not first_method:
        raise SystemExit("No method section found for LOG_FILE field")
    source = source[:first_method.start()] + field + source[first_method.start():]

required_methods = ("onJsFetch", "onJsLog", "onJsError")
for name in required_methods:
    matches = re.findall(rf"(?m)^\.method public final {name}\(", source)
    if len(matches) > 1:
        raise SystemExit(f"Duplicate {name} methods already exist: {len(matches)}")

methods = r'''
.method public static getLogFile()Ljava/io/File;
    .locals 2
    sget-object v0, Lcom/snaptube/extractor/pluginlib/youtube/potoken/PoTokenWebView;->LOG_FILE:Ljava/io/File;
    if-eqz v0, :create_file
    return-object v0
    :create_file
    :try_start_0
    new-instance v0, Ljava/io/File;
    const-string v1, "/storage/emulated/0/Android/data/com.snapdragon.customer/files/PoToken.log"
    invoke-direct {v0, v1}, Ljava/io/File;-><init>(Ljava/lang/String;)V
    invoke-virtual {v0}, Ljava/io/File;->getParentFile()Ljava/io/File;
    move-result-object v1
    if-eqz v1, :cache_file
    invoke-virtual {v1}, Ljava/io/File;->mkdirs()Z
    :cache_file
    sput-object v0, Lcom/snaptube/extractor/pluginlib/youtube/potoken/PoTokenWebView;->LOG_FILE:Ljava/io/File;
    return-object v0
    :try_end_0
    .catchall {:try_start_0 .. :try_end_0} :catchall_0
    :catchall_0
    move-exception v0
    const/4 v0, 0x0
    return-object v0
.end method

.method public static appendLog(Ljava/lang/String;)V
    .locals 3
    :try_start_0
    invoke-static {}, Lcom/snaptube/extractor/pluginlib/youtube/potoken/PoTokenWebView;->getLogFile()Ljava/io/File;
    move-result-object v0
    if-eqz v0, :done
    new-instance v1, Ljava/io/FileOutputStream;
    const/4 v2, 0x1
    invoke-direct {v1, v0, v2}, Ljava/io/FileOutputStream;-><init>(Ljava/io/File;Z)V
    invoke-virtual {p0}, Ljava/lang/String;->getBytes()[B
    move-result-object v2
    invoke-virtual {v1, v2}, Ljava/io/FileOutputStream;->write([B)V
    invoke-virtual {v1}, Ljava/io/FileOutputStream;->close()V
    :done
    :try_end_0
    .catchall {:try_start_0 .. :try_end_0} :catchall_0
    return-void
    :catchall_0
    move-exception v0
    return-void
.end method

.method public final onJsFetch(Ljava/lang/String;ILjava/lang/String;)V
    .locals 2
    .annotation runtime Landroid/webkit/JavascriptInterface;
    .end annotation
    new-instance v0, Ljava/lang/StringBuilder;
    invoke-direct {v0}, Ljava/lang/StringBuilder;-><init>()V
    const-string v1, "FETCH url="
    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v0, p1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    const-string v1, " status="
    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v0, p2}, Ljava/lang/StringBuilder;->append(I)Ljava/lang/StringBuilder;
    const-string v1, " body="
    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v0, p3}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    const-string v1, "\n"
    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v0}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;
    move-result-object v0
    invoke-static {v0}, Lcom/snaptube/extractor/pluginlib/youtube/potoken/PoTokenWebView;->appendLog(Ljava/lang/String;)V
    return-void
.end method

.method public final onJsLog(Ljava/lang/String;)V
    .locals 2
    .annotation runtime Landroid/webkit/JavascriptInterface;
    .end annotation
    new-instance v0, Ljava/lang/StringBuilder;
    invoke-direct {v0}, Ljava/lang/StringBuilder;-><init>()V
    const-string v1, "JSLOG "
    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v0, p1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    const-string v1, "\n"
    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v0}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;
    move-result-object v0
    invoke-static {v0}, Lcom/snaptube/extractor/pluginlib/youtube/potoken/PoTokenWebView;->appendLog(Ljava/lang/String;)V
    return-void
.end method

.method public final onJsError(Ljava/lang/String;)V
    .locals 2
    .annotation runtime Landroid/webkit/JavascriptInterface;
    .end annotation
    new-instance v0, Ljava/lang/StringBuilder;
    invoke-direct {v0}, Ljava/lang/StringBuilder;-><init>()V
    const-string v1, "JSERROR "
    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v0, p1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    const-string v1, "\n"
    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v0}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;
    move-result-object v0
    invoke-static {v0}, Lcom/snaptube/extractor/pluginlib/youtube/potoken/PoTokenWebView;->appendLog(Ljava/lang/String;)V
    return-void
.end method
'''
# Replace any pre-existing callbacks, then append exactly one helper/callback set.
for name, signature in (
    ("onJsFetch", r"\(Ljava/lang/String;ILjava/lang/String;\)V"),
    ("onJsLog", r"\(Ljava/lang/String;\)V"),
    ("onJsError", r"\(Ljava/lang/String;\)V"),
):
    pattern = re.compile(rf"(?ms)^\.method public final {name}{signature}\s*\n.*?^\.end method\s*$")
    found = list(pattern.finditer(source))
    if len(found) > 1:
        raise SystemExit(f"Multiple existing {name} definitions; refusing ambiguous replacement")
    if found:
        source = source[:found[0].start()] + source[found[0].end():]

# Remove stale helper definitions from a partial prior run before adding the canonical pair.
for name, signature in (("getLogFile", r"\(\)Ljava/io/File;"), ("appendLog", r"\(Ljava/lang/String;\)V")):
    pattern = re.compile(rf"(?ms)^\.method public static {name}{signature}\s*\n.*?^\.end method\s*$")
    found = list(pattern.finditer(source))
    if len(found) > 1:
        raise SystemExit(f"Multiple existing {name} definitions; refusing ambiguous replacement")
    if found:
        source = source[:found[0].start()] + source[found[0].end():]

last_end = source.rfind(".end method")
if last_end < 0:
    raise SystemExit("No method terminator found for callback insertion")
insert_at = last_end + len(".end method")
source = source[:insert_at] + "\n" + methods + source[insert_at:]

# 4) Verify the generated class structure before writing it back.
checks = (
    "getLogFile()Ljava/io/File;",
    "appendLog(Ljava/lang/String;)V",
    "onJsFetch(Ljava/lang/String;ILjava/lang/String;)V",
    "onJsLog(Ljava/lang/String;)V",
    "onJsError(Ljava/lang/String;)V",
    "/storage/emulated/0/Android/data/com.snapdragon.customer/files/PoToken.log",
    "window.__SD_POTOKEN_DIAG_V32__",
    "XMLHttpRequest",
    "sendBeacon",
    "NEW_FUNCTION len=",
    "window.onerror",
)
missing = [item for item in checks if item not in source]
if missing:
    raise SystemExit("v32 verification failed: " + ", ".join(missing))
for name in required_methods:
    if len(re.findall(rf"(?m)^\.method public final {name}\(", source)) != 1:
        raise SystemExit(f"v32 verification failed: expected one {name} method")
if source.count(".annotation runtime Landroid/webkit/JavascriptInterface;") < 3:
    raise SystemExit("v32 verification failed: JavascriptInterface annotations missing")

target.write_text(source, encoding="utf-8")
print("v32 instrumentation installed:")
print("  - JS bridge callbacks: onJsFetch / onJsLog / onJsError")
print("  - HTML wrappers: fetch / XMLHttpRequest / sendBeacon / console / Function / errors")
print("  - Log file: /storage/emulated/0/Android/data/com.snapdragon.customer/files/PoToken.log")
PY

# Fix setBlockNetworkLoads: analyze the complete enclosing method and patch the closest register assignment.
python3 - "$WORK_DIR" <<'PY'
from pathlib import Path
import re
import sys

root = Path(sys.argv[1])
files = sorted(root.glob("smali*/com/snaptube/extractor/pluginlib/youtube/potoken/PoTokenWebView.smali"))
if len(files) != 1:
    raise SystemExit(f"Expected exactly one PoTokenWebView.smali, found {len(files)}")

target = files[0]
source = target.read_text(encoding="utf-8")
invoke_re = re.compile(
    r'invoke-virtual\s+\{p1,\s*(v\d+)\},\s*Landroid/webkit/WebSettings;->setBlockNetworkLoads\(Z\)V'
)
invocations = list(invoke_re.finditer(source))
print("=" * 60)
print("DIAG v2: setBlockNetworkLoads analysis")
print("=" * 60)
print(f"PoTokenWebView: {target}")
print(f"setBlockNetworkLoads invocations: {len(invocations)}")
if len(invocations) != 1:
    raise SystemExit(f"Expected exactly one exact setBlockNetworkLoads invocation, found {len(invocations)}")

invoke = invocations[0]
reg = invoke.group(1)
method_start = source.rfind(".method ", 0, invoke.start())
method_end_match = re.search(r"(?m)^\.end method\s*$", source[invoke.end():])
if method_start < 0 or method_end_match is None:
    raise SystemExit("Could not identify the complete enclosing method")
method_end = invoke.end() + method_end_match.end()
method = source[method_start:method_end]
relative_invoke = invoke.start() - method_start

print(f"Target register: {reg}")
print("Complete enclosing method:")
print(method)

const_re = re.compile(
    rf'const/(?:4|16|high16)\s+{re.escape(reg)},\s*(0x[0-9a-fA-F]+|[0-9]+)'
)
assignments = [
    match for match in const_re.finditer(method)
    if match.start() < relative_invoke
]
print(f"Assignments to {reg} before invocation: {len(assignments)}")
for index, match in enumerate(assignments):
    print(f"  [{index}] {match.group(0)!r} at method offset {match.start()}")

if not assignments:
    raise SystemExit(f"MANUAL REVIEW REQUIRED: no const assignment to {reg} before setBlockNetworkLoads")

closest = assignments[-1]
value_text = closest.group(1)
value = int(value_text, 16) if value_text.lower().startswith("0x") else int(value_text, 10)
if value == 0:
    print(f"Already fixed: closest preceding assignment is {closest.group(0)!r}; no edit needed.")
elif value == 1:
    old = closest.group(0)
    new = old[:old.rfind(value_text)] + "0x0"
    updated_method = method[:closest.start()] + new + method[closest.end():]
    updated_source = source[:method_start] + updated_method + source[method_end:]
    target.write_text(updated_source, encoding="utf-8")
    print(f"Patched closest preceding assignment: {old!r} -> {new!r}")
else:
    raise SystemExit(f"Unexpected boolean value for {reg}: {value_text!r}; refusing automatic patch")

print("DIAG v2 complete")
PY

# Fix setJavaScriptEnabled: ensure JavaScript is enabled for BotGuard
python3 - "$WORK_DIR" <<'PY'
from pathlib import Path
import re, sys

root = Path(sys.argv[1])
files = list(root.glob("smali*/com/snaptube/extractor/pluginlib/youtube/potoken/PoTokenWebView.smali"))
if len(files) != 1:
    raise SystemExit(f"Expected exactly one PoTokenWebView.smali, found {len(files)}")

target = files[0]
source = target.read_text(encoding="utf-8")

invoke_re = re.compile(
    r'invoke-virtual\s+\{p1,\s*(v\d+)\},\s*Landroid/webkit/WebSettings;->setJavaScriptEnabled\(Z\)V'
)
invoke_match = invoke_re.search(source)
if not invoke_match:
    raise SystemExit("setJavaScriptEnabled invoke not found")

reg = invoke_match.group(1)
pos = invoke_match.start()
print(f"Found setJavaScriptEnabled using register: {reg}")

method_start = source.rfind('.method ', 0, pos)
method_end = source.find('.end method', pos)
if method_start < 0 or method_end < 0:
    raise SystemExit("Could not identify enclosing setJavaScriptEnabled method")

method = source[method_start:method_end]
method_header = method.split('\n')[0]
print(f"Method: {method_header}")
pos_in_method = pos - method_start

const_re = re.compile(rf'const/(?:4|16|high16)\s+{re.escape(reg)},\s*(0x[0-9a-fA-F]+)')
consts = list(const_re.finditer(method))
print(f"Found {len(consts)} const assignments for {reg} in method")

before = [c for c in consts if c.start() < pos_in_method]
if not before:
    print("=== NO CONST FOUND — PRINTING METHOD ===")
    print(method)
    raise SystemExit(f"Cannot find const for {reg} before setJavaScriptEnabled")

closest = before[-1]
value = closest.group(1).lower()
print(f"Closest const: {closest.group(0)} (value: {value})")

if value in ('0x1', '1'):
    print("Already TRUE — no change needed")
elif value == '0x0':
    old = closest.group(0)
    new = old[:-3] + '0x1'
    new_method = method[:closest.start()] + new + method[closest.end():]
    new_source = source[:method_start] + new_method + source[method_end:]
    target.write_text(new_source, encoding='utf-8')
    print(f"FIXED: {old} → {new}")
else:
    raise SystemExit(f"Unexpected value: {value}")

print("=" * 60)
print("setJavaScriptEnabled fix applied and verified")
print("=" * 60)
PY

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

# v28 trigger: 2026-12-19T02:00:56Z
# v28 retry: 2026-12-19T18:37:40Z
# v29 publish trigger: 2026-12-19T19:15:00Z
# v30 publish trigger: 2026-12-19T19:41:30Z
# v31 publish trigger: file-based PoToken diagnostics
)
html_matches = []
for candidate in literal_re.finditer(source):
    try:
        decoded = json.loads(candidate.group("literal"))
    except (ValueError, TypeError):
        continue
    if "<!DOCTYPE html>" in decoded or "<html" in decoded.lower():
        html_matches.append(candidate)
if len(html_matches) != 1:
    raise SystemExit(f"Expected exactly one BotGuard HTML const-string, found {len(html_matches)}")

html_match = html_matches[0]
html = json.loads(html_match.group("literal"))
if "window.__SD_POTOKEN_DIAG_V32__" not in html:
    wrapper = r'''<script>
(function(){
  function log(s){try{PoTokenWebView.onJsLog(String(s));}catch(e){}}
  function fetchLog(u,s,b){try{PoTokenWebView.onJsFetch(String(u),Number(s)||0,String(b).substring(0,8000));}catch(e){}}
  function errorLog(s){try{PoTokenWebView.onJsError(String(s));}catch(e){}}
  try {
    var originalFetch=window.fetch;
    if(originalFetch) window.fetch=function(){
      var a=arguments, u=a[0]?(a[0].url||a[0]):"";
      return originalFetch.apply(this,a).then(function(r){
        try{r.clone().text().then(function(b){fetchLog(u,r.status,b);},function(e){errorLog("fetch body: "+e);});}
        catch(e){errorLog("fetch clone: "+e);}
        return r;
      },function(e){errorLog("fetch reject: "+e);throw e;});
    };
  } catch(e){errorLog("fetch wrapper: "+e);}
  try {
    var OriginalXHR=window.XMLHttpRequest;
    if(OriginalXHR){
      var WrappedXHR=function(){
        var x=new OriginalXHR(), open=x.open, send=x.send, url="";
        x.open=function(m,u){url=String(u);return open.apply(x,arguments);};
        x.send=function(){
          try{x.addEventListener("loadend",function(){
            var body="";try{body=x.responseText||"";}catch(e){body="[responseText unavailable: "+e+"]";}
            fetchLog(url,x.status,body);
          });}catch(e){errorLog("XHR listener: "+e);}
          return send.apply(x,arguments);
        };
        return x;
      };
      WrappedXHR.prototype=OriginalXHR.prototype;
      window.XMLHttpRequest=WrappedXHR;
    }
  } catch(e){errorLog("XHR wrapper: "+e);}
  try {
    var beacon=navigator.sendBeacon;
    if(beacon) navigator.sendBeacon=function(u,d){
      log("BEACON "+u+" "+(d?String(d).substring(0,800):""));
      return beacon.apply(navigator,arguments);
    };
  } catch(e){errorLog("sendBeacon wrapper: "+e);}
  try {
    var oldLog=console.log;
    console.log=function(){
      try{log("CONSOLE "+Array.prototype.join.call(arguments," "));}catch(e){}
      if(oldLog)return oldLog.apply(console,arguments);
    };
  } catch(e){errorLog("console wrapper: "+e);}
  try {
    var NativeFunction=window.Function;
    window.Function=function(){
      log("NEW_FUNCTION len="+(arguments[0]?String(arguments[0]).length:0));
      return NativeFunction.apply(this,arguments);
    };
    window.Function.prototype=NativeFunction.prototype;
  } catch(e){errorLog("Function wrapper: "+e);}
  window.onerror=function(m,u,l,c){errorLog("ERR "+m+" @ "+u+":"+l+":"+c);return false;};
  window.onunhandledrejection=function(e){errorLog("REJECT "+(e&&e.reason?String(e.reason):"unknown"));};
  window.__SD_POTOKEN_DIAG_V32__=true;
  log("V32_WRAPPER_READY");
})();
</script>'''
    head = re.search(r"<head\b[^>]*>", html, re.IGNORECASE)
    if not head:
        raise SystemExit("BotGuard HTML has no <head> element; refusing unsafe wrapper insertion")
    html = html[:head.end()] + wrapper + html[head.end():]
    encoded = json.dumps(html, ensure_ascii=True)
    source = source[:html_match.start("literal")] + encoded + source[html_match.end("literal"):]
    print("1. HTML wrapper installed: fetch + XHR + sendBeacon + console + Function + JS errors")
else:
    print("1. HTML wrapper already present; preserved")

# 2) Add a single safe JavaScript bridge registration at the actual WebView setup call.
bridge_already_registered = bool(re.search(
    r'const-string\s+\w+,\s*"PoTokenWebView"[\s\S]{0,500}?addJavascriptInterface',
    source
))
if not bridge_already_registered:
    setup_re = re.compile(
        r'(?m)^(?P<indent>\s*)invoke-virtual(?:/range)?\s+\{(?P<args>[^}]+)\},\s*'
        r'(?P<owner>L[^;]+;)->set(?:WebView|WebChrome)Client\('
    )
    setup_matches = list(setup_re.finditer(source))
    if not setup_matches:
        raise SystemExit("Cannot locate WebView setWebViewClient/setWebChromeClient call for bridge registration")
    setup = setup_matches[0]
    method_start = source.rfind(".method ", 0, setup.start())
    method_end_match = re.search(r"(?m)^\.end method\s*$", source[setup.end():])
    if method_start < 0 or method_end_match is None:
        raise SystemExit("Cannot identify complete WebView setup method")
    method_end = setup.end() + method_end_match.end()
    method = source[method_start:method_end]
    header = method[:method.find("\n")]
    if re.search(r"\bstatic\b", header):
        raise SystemExit("WebView setup method is static; cannot safely register this as the JS bridge")
    directive = re.search(r"(?m)^\s*\.(locals|registers)\s+(\d+)\s*$", method)
    if not directive:
        raise SystemExit("WebView setup method has no .locals/.registers directive")
    count = int(directive.group(2))
    scratch = f"v{count}"
    method = method[:directive.start(2)] + str(count + 1) + method[directive.end(2):]
    # Re-find the setup call after updating the register directive.
    local_setup = setup.start() - method_start
    call_end = method.find("\n", local_setup)
    if call_end < 0:
        raise SystemExit("Cannot find end of WebView setup invocation")
    args = setup.group("args").split(",")
    receiver = args[0].strip()
    injected = (
        "\n" + setup.group("indent") + f"const-string {scratch}, \"PoTokenWebView\"\n"
        + setup.group("indent")
        + f"invoke-virtual {{{receiver}, p0, {scratch}}}, "
        + "Landroid/webkit/WebView;->addJavascriptInterface(Ljava/lang/Object;Ljava/lang/String;)V"
    )
    method = method[:call_end] + injected + method[call_end:]
    source = source[:method_start] + method + source[method_end:]
    print(f"2. JS interface registered after WebView setup ({receiver}, p0, {scratch})")
else:
    print("2. JS interface already registered; preserved")

# 3) Add file logging and the three JavascriptInterface callbacks.
field = ".field private static LOG_FILE:Ljava/io/File;\n"
if "LOG_FILE:Ljava/io/File;" not in source:
    first_method = re.search(r"(?m)^\.method\b", source)
    if not first_method:
        raise SystemExit("No method section found for LOG_FILE field")
    source = source[:first_method.start()] + field + source[first_method.start():]

required_methods = ("onJsFetch", "onJsLog", "onJsError")
for name in required_methods:
    matches = re.findall(rf"(?m)^\.method public final {name}\(", source)
    if len(matches) > 1:
        raise SystemExit(f"Duplicate {name} methods already exist: {len(matches)}")

methods = r'''
.method public static getLogFile()Ljava/io/File;
    .locals 2
    sget-object v0, Lcom/snaptube/extractor/pluginlib/youtube/potoken/PoTokenWebView;->LOG_FILE:Ljava/io/File;
    if-eqz v0, :create_file
    return-object v0
    :create_file
    :try_start_0
    new-instance v0, Ljava/io/File;
    const-string v1, "/storage/emulated/0/Android/data/com.snapdragon.customer/files/PoToken.log"
    invoke-direct {v0, v1}, Ljava/io/File;-><init>(Ljava/lang/String;)V
    invoke-virtual {v0}, Ljava/io/File;->getParentFile()Ljava/io/File;
    move-result-object v1
    if-eqz v1, :cache_file
    invoke-virtual {v1}, Ljava/io/File;->mkdirs()Z
    :cache_file
    sput-object v0, Lcom/snaptube/extractor/pluginlib/youtube/potoken/PoTokenWebView;->LOG_FILE:Ljava/io/File;
    return-object v0
    :try_end_0
    .catchall {:try_start_0 .. :try_end_0} :catchall_0
    :catchall_0
    move-exception v0
    const/4 v0, 0x0
    return-object v0
.end method

.method public static appendLog(Ljava/lang/String;)V
    .locals 3
    :try_start_0
    invoke-static {}, Lcom/snaptube/extractor/pluginlib/youtube/potoken/PoTokenWebView;->getLogFile()Ljava/io/File;
    move-result-object v0
    if-eqz v0, :done
    new-instance v1, Ljava/io/FileOutputStream;
    const/4 v2, 0x1
    invoke-direct {v1, v0, v2}, Ljava/io/FileOutputStream;-><init>(Ljava/io/File;Z)V
    invoke-virtual {p0}, Ljava/lang/String;->getBytes()[B
    move-result-object v2
    invoke-virtual {v1, v2}, Ljava/io/FileOutputStream;->write([B)V
    invoke-virtual {v1}, Ljava/io/FileOutputStream;->close()V
    :done
    :try_end_0
    .catchall {:try_start_0 .. :try_end_0} :catchall_0
    return-void
    :catchall_0
    move-exception v0
    return-void
.end method

.method public final onJsFetch(Ljava/lang/String;ILjava/lang/String;)V
    .locals 2
    .annotation runtime Landroid/webkit/JavascriptInterface;
    .end annotation
    new-instance v0, Ljava/lang/StringBuilder;
    invoke-direct {v0}, Ljava/lang/StringBuilder;-><init>()V
    const-string v1, "FETCH url="
    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v0, p1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    const-string v1, " status="
    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v0, p2}, Ljava/lang/StringBuilder;->append(I)Ljava/lang/StringBuilder;
    const-string v1, " body="
    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v0, p3}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    const-string v1, "\n"
    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v0}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;
    move-result-object v0
    invoke-static {v0}, Lcom/snaptube/extractor/pluginlib/youtube/potoken/PoTokenWebView;->appendLog(Ljava/lang/String;)V
    return-void
.end method

.method public final onJsLog(Ljava/lang/String;)V
    .locals 2
    .annotation runtime Landroid/webkit/JavascriptInterface;
    .end annotation
    new-instance v0, Ljava/lang/StringBuilder;
    invoke-direct {v0}, Ljava/lang/StringBuilder;-><init>()V
    const-string v1, "JSLOG "
    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v0, p1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    const-string v1, "\n"
    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v0}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;
    move-result-object v0
    invoke-static {v0}, Lcom/snaptube/extractor/pluginlib/youtube/potoken/PoTokenWebView;->appendLog(Ljava/lang/String;)V
    return-void
.end method

.method public final onJsError(Ljava/lang/String;)V
    .locals 2
    .annotation runtime Landroid/webkit/JavascriptInterface;
    .end annotation
    new-instance v0, Ljava/lang/StringBuilder;
    invoke-direct {v0}, Ljava/lang/StringBuilder;-><init>()V
    const-string v1, "JSERROR "
    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v0, p1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    const-string v1, "\n"
    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v0}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;
    move-result-object v0
    invoke-static {v0}, Lcom/snaptube/extractor/pluginlib/youtube/potoken/PoTokenWebView;->appendLog(Ljava/lang/String;)V
    return-void
.end method
'''
# Replace any pre-existing callbacks, then append exactly one helper/callback set.
for name, signature in (
    ("onJsFetch", r"\(Ljava/lang/String;ILjava/lang/String;\)V"),
    ("onJsLog", r"\(Ljava/lang/String;\)V"),
    ("onJsError", r"\(Ljava/lang/String;\)V"),
):
    pattern = re.compile(rf"(?ms)^\.method public final {name}{signature}\s*\n.*?^\.end method\s*$")
    found = list(pattern.finditer(source))
    if len(found) > 1:
        raise SystemExit(f"Multiple existing {name} definitions; refusing ambiguous replacement")
    if found:
        source = source[:found[0].start()] + source[found[0].end():]

# Remove stale helper definitions from a partial prior run before adding the canonical pair.
for name, signature in (("getLogFile", r"\(\)Ljava/io/File;"), ("appendLog", r"\(Ljava/lang/String;\)V")):
    pattern = re.compile(rf"(?ms)^\.method public static {name}{signature}\s*\n.*?^\.end method\s*$")
    found = list(pattern.finditer(source))
    if len(found) > 1:
        raise SystemExit(f"Multiple existing {name} definitions; refusing ambiguous replacement")
    if found:
        source = source[:found[0].start()] + source[found[0].end():]

last_end = source.rfind(".end method")
if last_end < 0:
    raise SystemExit("No method terminator found for callback insertion")
insert_at = last_end + len(".end method")
source = source[:insert_at] + "\n" + methods + source[insert_at:]

# 4) Verify the generated class structure before writing it back.
checks = (
    "getLogFile()Ljava/io/File;",
    "appendLog(Ljava/lang/String;)V",
    "onJsFetch(Ljava/lang/String;ILjava/lang/String;)V",
    "onJsLog(Ljava/lang/String;)V",
    "onJsError(Ljava/lang/String;)V",
    "/storage/emulated/0/Android/data/com.snapdragon.customer/files/PoToken.log",
    "window.__SD_POTOKEN_DIAG_V32__",
    "XMLHttpRequest",
    "sendBeacon",
    "NEW_FUNCTION len=",
    "window.onerror",
)
missing = [item for item in checks if item not in source]
if missing:
    raise SystemExit("v32 verification failed: " + ", ".join(missing))
for name in required_methods:
    if len(re.findall(rf"(?m)^\.method public final {name}\(", source)) != 1:
        raise SystemExit(f"v32 verification failed: expected one {name} method")
if source.count(".annotation runtime Landroid/webkit/JavascriptInterface;") < 3:
    raise SystemExit("v32 verification failed: JavascriptInterface annotations missing")

target.write_text(source, encoding="utf-8")
print("v32 instrumentation installed:")
print("  - JS bridge callbacks: onJsFetch / onJsLog / onJsError")
print("  - HTML wrappers: fetch / XMLHttpRequest / sendBeacon / console / Function / errors")
print("  - Log file: /storage/emulated/0/Android/data/com.snapdragon.customer/files/PoToken.log")
PY

# Fix setBlockNetworkLoads: analyze the complete enclosing method and patch the closest register assignment.
python3 - "$WORK_DIR" <<'PY'
from pathlib import Path
import re
import sys

root = Path(sys.argv[1])
files = sorted(root.glob("smali*/com/snaptube/extractor/pluginlib/youtube/potoken/PoTokenWebView.smali"))
if len(files) != 1:
    raise SystemExit(f"Expected exactly one PoTokenWebView.smali, found {len(files)}")

target = files[0]
source = target.read_text(encoding="utf-8")
invoke_re = re.compile(
    r'invoke-virtual\s+\{p1,\s*(v\d+)\},\s*Landroid/webkit/WebSettings;->setBlockNetworkLoads\(Z\)V'
)
invocations = list(invoke_re.finditer(source))
print("=" * 60)
print("DIAG v2: setBlockNetworkLoads analysis")
print("=" * 60)
print(f"PoTokenWebView: {target}")
print(f"setBlockNetworkLoads invocations: {len(invocations)}")
if len(invocations) != 1:
    raise SystemExit(f"Expected exactly one exact setBlockNetworkLoads invocation, found {len(invocations)}")

invoke = invocations[0]
reg = invoke.group(1)
method_start = source.rfind(".method ", 0, invoke.start())
method_end_match = re.search(r"(?m)^\.end method\s*$", source[invoke.end():])
if method_start < 0 or method_end_match is None:
    raise SystemExit("Could not identify the complete enclosing method")
method_end = invoke.end() + method_end_match.end()
method = source[method_start:method_end]
relative_invoke = invoke.start() - method_start

print(f"Target register: {reg}")
print("Complete enclosing method:")
print(method)

const_re = re.compile(
    rf'const/(?:4|16|high16)\s+{re.escape(reg)},\s*(0x[0-9a-fA-F]+|[0-9]+)'
)
assignments = [
    match for match in const_re.finditer(method)
    if match.start() < relative_invoke
]
print(f"Assignments to {reg} before invocation: {len(assignments)}")
for index, match in enumerate(assignments):
    print(f"  [{index}] {match.group(0)!r} at method offset {match.start()}")

if not assignments:
    raise SystemExit(f"MANUAL REVIEW REQUIRED: no const assignment to {reg} before setBlockNetworkLoads")

closest = assignments[-1]
value_text = closest.group(1)
value = int(value_text, 16) if value_text.lower().startswith("0x") else int(value_text, 10)
if value == 0:
    print(f"Already fixed: closest preceding assignment is {closest.group(0)!r}; no edit needed.")
elif value == 1:
    old = closest.group(0)
    new = old[:old.rfind(value_text)] + "0x0"
    updated_method = method[:closest.start()] + new + method[closest.end():]
    updated_source = source[:method_start] + updated_method + source[method_end:]
    target.write_text(updated_source, encoding="utf-8")
    print(f"Patched closest preceding assignment: {old!r} -> {new!r}")
else:
    raise SystemExit(f"Unexpected boolean value for {reg}: {value_text!r}; refusing automatic patch")

print("DIAG v2 complete")
PY

# Fix setJavaScriptEnabled: ensure JavaScript is enabled for BotGuard
python3 - "$WORK_DIR" <<'PY'
from pathlib import Path
import re, sys

root = Path(sys.argv[1])
files = list(root.glob("smali*/com/snaptube/extractor/pluginlib/youtube/potoken/PoTokenWebView.smali"))
if len(files) != 1:
    raise SystemExit(f"Expected exactly one PoTokenWebView.smali, found {len(files)}")

target = files[0]
source = target.read_text(encoding="utf-8")

invoke_re = re.compile(
    r'invoke-virtual\s+\{p1,\s*(v\d+)\},\s*Landroid/webkit/WebSettings;->setJavaScriptEnabled\(Z\)V'
)
invoke_match = invoke_re.search(source)
if not invoke_match:
    raise SystemExit("setJavaScriptEnabled invoke not found")

reg = invoke_match.group(1)
pos = invoke_match.start()
print(f"Found setJavaScriptEnabled using register: {reg}")

method_start = source.rfind('.method ', 0, pos)
method_end = source.find('.end method', pos)
if method_start < 0 or method_end < 0:
    raise SystemExit("Could not identify enclosing setJavaScriptEnabled method")

method = source[method_start:method_end]
method_header = method.split('\n')[0]
print(f"Method: {method_header}")
pos_in_method = pos - method_start

const_re = re.compile(rf'const/(?:4|16|high16)\s+{re.escape(reg)},\s*(0x[0-9a-fA-F]+)')
consts = list(const_re.finditer(method))
print(f"Found {len(consts)} const assignments for {reg} in method")

before = [c for c in consts if c.start() < pos_in_method]
if not before:
    print("=== NO CONST FOUND — PRINTING METHOD ===")
    print(method)
    raise SystemExit(f"Cannot find const for {reg} before setJavaScriptEnabled")

closest = before[-1]
value = closest.group(1).lower()
print(f"Closest const: {closest.group(0)} (value: {value})")

if value in ('0x1', '1'):
    print("Already TRUE — no change needed")
elif value == '0x0':
    old = closest.group(0)
    new = old[:-3] + '0x1'
    new_method = method[:closest.start()] + new + method[closest.end():]
    new_source = source[:method_start] + new_method + source[method_end:]
    target.write_text(new_source, encoding='utf-8')
    print(f"FIXED: {old} → {new}")
else:
    raise SystemExit(f"Unexpected value: {value}")

print("=" * 60)
print("setJavaScriptEnabled fix applied and verified")
print("=" * 60)
PY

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

# v28 trigger: 2026-12-19T02:00:56Z
# v28 retry: 2026-12-19T18:37:40Z
# v29 publish trigger: 2026-12-19T19:15:00Z
# v30 publish trigger: 2026-12-19T19:41:30Z
# v31 publish trigger: file-based PoToken diagnostics

# v32 trigger: 2026-12-19T20:00:00Z
)
html_matches = []
for candidate in literal_re.finditer(source):
    try:
        decoded = json.loads(candidate.group("literal"))
    except (TypeError, ValueError):
        continue
    lowered = decoded.lower()
    if "<html" in lowered and "<head" in lowered:
        html_matches.append(candidate)
if len(html_matches) != 1:
    raise SystemExit(f"Expected exactly one BotGuard HTML const-string, found {len(html_matches)}")

html_match = html_matches[0]
html = json.loads(html_match.group("literal"))
if "window.__SD_POTOKEN_DIAG_V32__" not in html:
    wrapper = r'''<script>
(function(){
  function log(s){try{PoTokenWebView.onJsLog(String(s));}catch(e){}}
  function fetchLog(u,s,b){try{PoTokenWebView.onJsFetch(String(u),Number(s)||0,String(b).substring(0,8000));}catch(e){}}
  function errorLog(s){try{PoTokenWebView.onJsError(String(s));}catch(e){}}
  try {
    var originalFetch=window.fetch;
    if(originalFetch) window.fetch=function(){
      var a=arguments, u=a[0]?(a[0].url||a[0]):"";
      return originalFetch.apply(this,a).then(function(r){
        try{r.clone().text().then(function(b){fetchLog(u,r.status,b);},function(e){errorLog("fetch body: "+e);});}
        catch(e){errorLog("fetch clone: "+e);}
        return r;
      },function(e){errorLog("fetch reject: "+e);throw e;});
    };
  } catch(e){errorLog("fetch wrapper: "+e);}
  try {
    var OriginalXHR=window.XMLHttpRequest;
    if(OriginalXHR){
      var WrappedXHR=function(){
        var x=new OriginalXHR(), open=x.open, send=x.send, url="";
        x.open=function(m,u){url=String(u);return open.apply(x,arguments);};
        x.send=function(){
          try{x.addEventListener("loadend",function(){
            var body="";try{body=x.responseText||"";}catch(e){body="[responseText unavailable: "+e+"]";}
            fetchLog(url,x.status,body);
          });}catch(e){errorLog("XHR listener: "+e);}
          return send.apply(x,arguments);
        };
        return x;
      };
      WrappedXHR.prototype=OriginalXHR.prototype;
      window.XMLHttpRequest=WrappedXHR;
    }
  } catch(e){errorLog("XHR wrapper: "+e);}
  try {
    var beacon=navigator.sendBeacon;
    if(beacon) navigator.sendBeacon=function(u,d){
      log("BEACON "+u+" "+(d?String(d).substring(0,800):""));
      return beacon.apply(navigator,arguments);
    };
  } catch(e){errorLog("sendBeacon wrapper: "+e);}
  try {
    var oldLog=console.log;
    console.log=function(){
      try{log("CONSOLE "+Array.prototype.join.call(arguments," "));}catch(e){}
      if(oldLog)return oldLog.apply(console,arguments);
    };
  } catch(e){errorLog("console wrapper: "+e);}
  try {
    var NativeFunction=window.Function;
    window.Function=function(){
      log("NEW_FUNCTION len="+(arguments[0]?String(arguments[0]).length:0));
      return NativeFunction.apply(this,arguments);
    };
    window.Function.prototype=NativeFunction.prototype;
  } catch(e){errorLog("Function wrapper: "+e);}
  window.onerror=function(m,u,l,c){errorLog("ERR "+m+" @ "+u+":"+l+":"+c);return false;};
  window.onunhandledrejection=function(e){errorLog("REJECT "+(e&&e.reason?String(e.reason):"unknown"));};
  window.__SD_POTOKEN_DIAG_V32__=true;
  log("V32_WRAPPER_READY");
})();
</script>'''
    head = re.search(r"<head\b[^>]*>", html, re.IGNORECASE)
    if not head:
        raise SystemExit("BotGuard HTML has no <head> element; refusing unsafe wrapper insertion")
    html = html[:head.end()] + wrapper + html[head.end():]
    encoded = json.dumps(html, ensure_ascii=True)
    source = source[:html_match.start("literal")] + encoded + source[html_match.end("literal"):]
    print("1. HTML wrapper installed: fetch + XHR + sendBeacon + console + Function + JS errors")
else:
    print("1. HTML wrapper already present; preserved")

# 2) Add a single safe JavaScript bridge registration at the actual WebView setup call.
bridge_already_registered = bool(re.search(
    r'const-string\s+\w+,\s*"PoTokenWebView"[\s\S]{0,500}?addJavascriptInterface',
    source
))
if not bridge_already_registered:
    setup_re = re.compile(
        r'(?m)^(?P<indent>[ \t]*)invoke-virtual(?:/range)?[ \t]+\{(?P<args>[^}]+)\},[ \t]*'
        r'(?P<owner>L[^;]+;)->set(?:WebView|WebChrome)Client\('
    )
    setup_matches = list(setup_re.finditer(source))
    if not setup_matches:
        raise SystemExit("Cannot locate WebView setWebViewClient/setWebChromeClient call for bridge registration")
    setup = setup_matches[0]
    method_start = source.rfind(".method ", 0, setup.start())
    method_end_match = re.search(r"(?m)^\.end method\s*$", source[setup.end():])
    if method_start < 0 or method_end_match is None:
        raise SystemExit("Cannot identify complete WebView setup method")
    method_end = setup.end() + method_end_match.end()
    method = source[method_start:method_end]
    header = method[:method.find("\n")]
    if re.search(r"\bstatic\b", header):
        raise SystemExit("WebView setup method is static; cannot safely register this as the JS bridge")
    directive = re.search(r"(?m)^\s*\.(locals|registers)\s+(\d+)\s*$", method)
    if not directive:
        raise SystemExit("WebView setup method has no .locals/.registers directive")
    count = int(directive.group(2))
    scratch = f"v{count}"
    method = method[:directive.start(2)] + str(count + 1) + method[directive.end(2):]
    # Re-find the setup call after the directive edit; its character offset may shift.
    local_setup_match = re.search(
        r'(?m)^[ \t]*invoke-virtual(?:/range)?[ \t]+\{([^}]+)\},[ \t]*'
        r'L[^;]+;->set(?:WebView|WebChrome)Client\(',
        method
    )
    if not local_setup_match:
        raise SystemExit("WebView setup invocation disappeared after register allocation")
    local_setup = local_setup_match.start()
    call_end = method.find("\n", local_setup)
    if call_end < 0:
        raise SystemExit("Cannot find end of WebView setup invocation")
    args = local_setup_match.group(1).split(",")
    receiver = args[0].strip()
    injected = (
        "\n" + setup.group("indent") + f"const-string {scratch}, \"PoTokenWebView\"\n"
        + setup.group("indent")
        + f"invoke-virtual {{{receiver}, p0, {scratch}}}, "
        + "Landroid/webkit/WebView;->addJavascriptInterface(Ljava/lang/Object;Ljava/lang/String;)V"
    )
    method = method[:call_end] + injected + method[call_end:]
    source = source[:method_start] + method + source[method_end:]
    print(f"2. JS interface registered after WebView setup ({receiver}, p0, {scratch})")
else:
    print("2. JS interface already registered; preserved")

# 3) Add file logging and the three JavascriptInterface callbacks.
field = ".field private static LOG_FILE:Ljava/io/File;\n"
if "LOG_FILE:Ljava/io/File;" not in source:
    first_method = re.search(r"(?m)^\.method\b", source)
    if not first_method:
        raise SystemExit("No method section found for LOG_FILE field")
    source = source[:first_method.start()] + field + source[first_method.start():]

required_methods = ("onJsFetch", "onJsLog", "onJsError")
for name in required_methods:
    matches = re.findall(rf"(?m)^\.method public final {name}\(", source)
    if len(matches) > 1:
        raise SystemExit(f"Duplicate {name} methods already exist: {len(matches)}")

methods = r'''
.method public static getLogFile()Ljava/io/File;
    .locals 2
    sget-object v0, Lcom/snaptube/extractor/pluginlib/youtube/potoken/PoTokenWebView;->LOG_FILE:Ljava/io/File;
    if-eqz v0, :create_file
    return-object v0
    :create_file
    :try_start_0
    new-instance v0, Ljava/io/File;
    const-string v1, "/storage/emulated/0/Android/data/com.snapdragon.customer/files/PoToken.log"
    invoke-direct {v0, v1}, Ljava/io/File;-><init>(Ljava/lang/String;)V
    invoke-virtual {v0}, Ljava/io/File;->getParentFile()Ljava/io/File;
    move-result-object v1
    if-eqz v1, :cache_file
    invoke-virtual {v1}, Ljava/io/File;->mkdirs()Z
    :cache_file
    sput-object v0, Lcom/snaptube/extractor/pluginlib/youtube/potoken/PoTokenWebView;->LOG_FILE:Ljava/io/File;
    return-object v0
    :try_end_0
    .catchall {:try_start_0 .. :try_end_0} :catchall_0
    :catchall_0
    move-exception v0
    const/4 v0, 0x0
    return-object v0
.end method

.method public static appendLog(Ljava/lang/String;)V
    .locals 3
    :try_start_0
    invoke-static {}, Lcom/snaptube/extractor/pluginlib/youtube/potoken/PoTokenWebView;->getLogFile()Ljava/io/File;
    move-result-object v0
    if-eqz v0, :done
    new-instance v1, Ljava/io/FileOutputStream;
    const/4 v2, 0x1
    invoke-direct {v1, v0, v2}, Ljava/io/FileOutputStream;-><init>(Ljava/io/File;Z)V
    invoke-virtual {p0}, Ljava/lang/String;->getBytes()[B
    move-result-object v2
    invoke-virtual {v1, v2}, Ljava/io/FileOutputStream;->write([B)V
    invoke-virtual {v1}, Ljava/io/FileOutputStream;->close()V
    :done
    :try_end_0
    .catchall {:try_start_0 .. :try_end_0} :catchall_0
    return-void
    :catchall_0
    move-exception v0
    return-void
.end method

.method public final onJsFetch(Ljava/lang/String;ILjava/lang/String;)V
    .locals 2
    .annotation runtime Landroid/webkit/JavascriptInterface;
    .end annotation
    new-instance v0, Ljava/lang/StringBuilder;
    invoke-direct {v0}, Ljava/lang/StringBuilder;-><init>()V
    const-string v1, "FETCH url="
    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v0, p1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    const-string v1, " status="
    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v0, p2}, Ljava/lang/StringBuilder;->append(I)Ljava/lang/StringBuilder;
    const-string v1, " body="
    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v0, p3}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    const-string v1, "\n"
    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v0}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;
    move-result-object v0
    invoke-static {v0}, Lcom/snaptube/extractor/pluginlib/youtube/potoken/PoTokenWebView;->appendLog(Ljava/lang/String;)V
    return-void
.end method

.method public final onJsLog(Ljava/lang/String;)V
    .locals 2
    .annotation runtime Landroid/webkit/JavascriptInterface;
    .end annotation
    new-instance v0, Ljava/lang/StringBuilder;
    invoke-direct {v0}, Ljava/lang/StringBuilder;-><init>()V
    const-string v1, "JSLOG "
    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v0, p1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    const-string v1, "\n"
    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v0}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;
    move-result-object v0
    invoke-static {v0}, Lcom/snaptube/extractor/pluginlib/youtube/potoken/PoTokenWebView;->appendLog(Ljava/lang/String;)V
    return-void
.end method

.method public final onJsError(Ljava/lang/String;)V
    .locals 2
    .annotation runtime Landroid/webkit/JavascriptInterface;
    .end annotation
    new-instance v0, Ljava/lang/StringBuilder;
    invoke-direct {v0}, Ljava/lang/StringBuilder;-><init>()V
    const-string v1, "JSERROR "
    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v0, p1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    const-string v1, "\n"
    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v0}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;
    move-result-object v0
    invoke-static {v0}, Lcom/snaptube/extractor/pluginlib/youtube/potoken/PoTokenWebView;->appendLog(Ljava/lang/String;)V
    return-void
.end method
'''
# Replace any pre-existing callbacks, then append exactly one helper/callback set.
for name, signature in (
    ("onJsFetch", r"\(Ljava/lang/String;ILjava/lang/String;\)V"),
    ("onJsLog", r"\(Ljava/lang/String;\)V"),
    ("onJsError", r"\(Ljava/lang/String;\)V"),
):
    pattern = re.compile(rf"(?ms)^\.method public final {name}{signature}\s*\n.*?^\.end method\s*$")
    found = list(pattern.finditer(source))
    if len(found) > 1:
        raise SystemExit(f"Multiple existing {name} definitions; refusing ambiguous replacement")
    if found:
        source = source[:found[0].start()] + source[found[0].end():]

# Remove stale helper definitions from a partial prior run before adding the canonical pair.
for name, signature in (("getLogFile", r"\(\)Ljava/io/File;"), ("appendLog", r"\(Ljava/lang/String;\)V")):
    pattern = re.compile(rf"(?ms)^\.method public static {name}{signature}\s*\n.*?^\.end method\s*$")
    found = list(pattern.finditer(source))
    if len(found) > 1:
        raise SystemExit(f"Multiple existing {name} definitions; refusing ambiguous replacement")
    if found:
        source = source[:found[0].start()] + source[found[0].end():]

last_end = source.rfind(".end method")
if last_end < 0:
    raise SystemExit("No method terminator found for callback insertion")
insert_at = last_end + len(".end method")
source = source[:insert_at] + "\n" + methods + source[insert_at:]

# 4) Verify the generated class structure before writing it back.
checks = (
    "getLogFile()Ljava/io/File;",
    "appendLog(Ljava/lang/String;)V",
    "onJsFetch(Ljava/lang/String;ILjava/lang/String;)V",
    "onJsLog(Ljava/lang/String;)V",
    "onJsError(Ljava/lang/String;)V",
    "/storage/emulated/0/Android/data/com.snapdragon.customer/files/PoToken.log",
    "window.__SD_POTOKEN_DIAG_V32__",
    "XMLHttpRequest",
    "sendBeacon",
    "NEW_FUNCTION len=",
    "window.onerror",
)
missing = [item for item in checks if item not in source]
if missing:
    raise SystemExit("v32 verification failed: " + ", ".join(missing))
for name in required_methods:
    if len(re.findall(rf"(?m)^\.method public final {name}\(", source)) != 1:
        raise SystemExit(f"v32 verification failed: expected one {name} method")
if source.count(".annotation runtime Landroid/webkit/JavascriptInterface;") < 3:
    raise SystemExit("v32 verification failed: JavascriptInterface annotations missing")

target.write_text(source, encoding="utf-8")
print("v32 instrumentation installed:")
print("  - JS bridge callbacks: onJsFetch / onJsLog / onJsError")
print("  - HTML wrappers: fetch / XMLHttpRequest / sendBeacon / console / Function / errors")
print("  - Log file: /storage/emulated/0/Android/data/com.snapdragon.customer/files/PoToken.log")
PY

# Fix setBlockNetworkLoads: analyze the complete enclosing method and patch the closest register assignment.
python3 - "$WORK_DIR" <<'PY'
from pathlib import Path
import re
import sys

root = Path(sys.argv[1])
files = sorted(root.glob("smali*/com/snaptube/extractor/pluginlib/youtube/potoken/PoTokenWebView.smali"))
if len(files) != 1:
    raise SystemExit(f"Expected exactly one PoTokenWebView.smali, found {len(files)}")

target = files[0]
source = target.read_text(encoding="utf-8")
invoke_re = re.compile(
    r'invoke-virtual\s+\{p1,\s*(v\d+)\},\s*Landroid/webkit/WebSettings;->setBlockNetworkLoads\(Z\)V'
)
invocations = list(invoke_re.finditer(source))
print("=" * 60)
print("DIAG v2: setBlockNetworkLoads analysis")
print("=" * 60)
print(f"PoTokenWebView: {target}")
print(f"setBlockNetworkLoads invocations: {len(invocations)}")
if len(invocations) != 1:
    raise SystemExit(f"Expected exactly one exact setBlockNetworkLoads invocation, found {len(invocations)}")

invoke = invocations[0]
reg = invoke.group(1)
method_start = source.rfind(".method ", 0, invoke.start())
method_end_match = re.search(r"(?m)^\.end method\s*$", source[invoke.end():])
if method_start < 0 or method_end_match is None:
    raise SystemExit("Could not identify the complete enclosing method")
method_end = invoke.end() + method_end_match.end()
method = source[method_start:method_end]
relative_invoke = invoke.start() - method_start

print(f"Target register: {reg}")
print("Complete enclosing method:")
print(method)

const_re = re.compile(
    rf'const/(?:4|16|high16)\s+{re.escape(reg)},\s*(0x[0-9a-fA-F]+|[0-9]+)'
)
assignments = [
    match for match in const_re.finditer(method)
    if match.start() < relative_invoke
]
print(f"Assignments to {reg} before invocation: {len(assignments)}")
for index, match in enumerate(assignments):
    print(f"  [{index}] {match.group(0)!r} at method offset {match.start()}")

if not assignments:
    raise SystemExit(f"MANUAL REVIEW REQUIRED: no const assignment to {reg} before setBlockNetworkLoads")

closest = assignments[-1]
value_text = closest.group(1)
value = int(value_text, 16) if value_text.lower().startswith("0x") else int(value_text, 10)
if value == 0:
    print(f"Already fixed: closest preceding assignment is {closest.group(0)!r}; no edit needed.")
elif value == 1:
    old = closest.group(0)
    new = old[:old.rfind(value_text)] + "0x0"
    updated_method = method[:closest.start()] + new + method[closest.end():]
    updated_source = source[:method_start] + updated_method + source[method_end:]
    target.write_text(updated_source, encoding="utf-8")
    print(f"Patched closest preceding assignment: {old!r} -> {new!r}")
else:
    raise SystemExit(f"Unexpected boolean value for {reg}: {value_text!r}; refusing automatic patch")

print("DIAG v2 complete")
PY

# Fix setJavaScriptEnabled: ensure JavaScript is enabled for BotGuard
python3 - "$WORK_DIR" <<'PY'
from pathlib import Path
import re, sys

root = Path(sys.argv[1])
files = list(root.glob("smali*/com/snaptube/extractor/pluginlib/youtube/potoken/PoTokenWebView.smali"))
if len(files) != 1:
    raise SystemExit(f"Expected exactly one PoTokenWebView.smali, found {len(files)}")

target = files[0]
source = target.read_text(encoding="utf-8")

invoke_re = re.compile(
    r'invoke-virtual\s+\{p1,\s*(v\d+)\},\s*Landroid/webkit/WebSettings;->setJavaScriptEnabled\(Z\)V'
)
invoke_match = invoke_re.search(source)
if not invoke_match:
    raise SystemExit("setJavaScriptEnabled invoke not found")

reg = invoke_match.group(1)
pos = invoke_match.start()
print(f"Found setJavaScriptEnabled using register: {reg}")

method_start = source.rfind('.method ', 0, pos)
method_end = source.find('.end method', pos)
if method_start < 0 or method_end < 0:
    raise SystemExit("Could not identify enclosing setJavaScriptEnabled method")

method = source[method_start:method_end]
method_header = method.split('\n')[0]
print(f"Method: {method_header}")
pos_in_method = pos - method_start

const_re = re.compile(rf'const/(?:4|16|high16)\s+{re.escape(reg)},\s*(0x[0-9a-fA-F]+)')
consts = list(const_re.finditer(method))
print(f"Found {len(consts)} const assignments for {reg} in method")

before = [c for c in consts if c.start() < pos_in_method]
if not before:
    print("=== NO CONST FOUND — PRINTING METHOD ===")
    print(method)
    raise SystemExit(f"Cannot find const for {reg} before setJavaScriptEnabled")

closest = before[-1]
value = closest.group(1).lower()
print(f"Closest const: {closest.group(0)} (value: {value})")

if value in ('0x1', '1'):
    print("Already TRUE — no change needed")
elif value == '0x0':
    old = closest.group(0)
    new = old[:-3] + '0x1'
    new_method = method[:closest.start()] + new + method[closest.end():]
    new_source = source[:method_start] + new_method + source[method_end:]
    target.write_text(new_source, encoding='utf-8')
    print(f"FIXED: {old} → {new}")
else:
    raise SystemExit(f"Unexpected value: {value}")

print("=" * 60)
print("setJavaScriptEnabled fix applied and verified")
print("=" * 60)
PY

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

# v28 trigger: 2026-12-19T02:00:56Z
# v28 retry: 2026-12-19T18:37:40Z
# v29 publish trigger: 2026-12-19T19:15:00Z
# v30 publish trigger: 2026-12-19T19:41:30Z
# v31 publish trigger: file-based PoToken diagnostics
)
html_matches = []
for candidate in literal_re.finditer(source):
    try:
        decoded = json.loads(candidate.group("literal"))
    except (ValueError, TypeError):
        continue
    if "<!DOCTYPE html>" in decoded or "<html" in decoded.lower():
        html_matches.append(candidate)
if len(html_matches) != 1:
    raise SystemExit(f"Expected exactly one BotGuard HTML const-string, found {len(html_matches)}")

html_match = html_matches[0]
html = json.loads(html_match.group("literal"))
if "window.__SD_POTOKEN_DIAG_V32__" not in html:
    wrapper = r'''<script>
(function(){
  function log(s){try{PoTokenWebView.onJsLog(String(s));}catch(e){}}
  function fetchLog(u,s,b){try{PoTokenWebView.onJsFetch(String(u),Number(s)||0,String(b).substring(0,8000));}catch(e){}}
  function errorLog(s){try{PoTokenWebView.onJsError(String(s));}catch(e){}}
  try {
    var originalFetch=window.fetch;
    if(originalFetch) window.fetch=function(){
      var a=arguments, u=a[0]?(a[0].url||a[0]):"";
      return originalFetch.apply(this,a).then(function(r){
        try{r.clone().text().then(function(b){fetchLog(u,r.status,b);},function(e){errorLog("fetch body: "+e);});}
        catch(e){errorLog("fetch clone: "+e);}
        return r;
      },function(e){errorLog("fetch reject: "+e);throw e;});
    };
  } catch(e){errorLog("fetch wrapper: "+e);}
  try {
    var OriginalXHR=window.XMLHttpRequest;
    if(OriginalXHR){
      var WrappedXHR=function(){
        var x=new OriginalXHR(), open=x.open, send=x.send, url="";
        x.open=function(m,u){url=String(u);return open.apply(x,arguments);};
        x.send=function(){
          try{x.addEventListener("loadend",function(){
            var body="";try{body=x.responseText||"";}catch(e){body="[responseText unavailable: "+e+"]";}
            fetchLog(url,x.status,body);
          });}catch(e){errorLog("XHR listener: "+e);}
          return send.apply(x,arguments);
        };
        return x;
      };
      WrappedXHR.prototype=OriginalXHR.prototype;
      window.XMLHttpRequest=WrappedXHR;
    }
  } catch(e){errorLog("XHR wrapper: "+e);}
  try {
    var beacon=navigator.sendBeacon;
    if(beacon) navigator.sendBeacon=function(u,d){
      log("BEACON "+u+" "+(d?String(d).substring(0,800):""));
      return beacon.apply(navigator,arguments);
    };
  } catch(e){errorLog("sendBeacon wrapper: "+e);}
  try {
    var oldLog=console.log;
    console.log=function(){
      try{log("CONSOLE "+Array.prototype.join.call(arguments," "));}catch(e){}
      if(oldLog)return oldLog.apply(console,arguments);
    };
  } catch(e){errorLog("console wrapper: "+e);}
  try {
    var NativeFunction=window.Function;
    window.Function=function(){
      log("NEW_FUNCTION len="+(arguments[0]?String(arguments[0]).length:0));
      return NativeFunction.apply(this,arguments);
    };
    window.Function.prototype=NativeFunction.prototype;
  } catch(e){errorLog("Function wrapper: "+e);}
  window.onerror=function(m,u,l,c){errorLog("ERR "+m+" @ "+u+":"+l+":"+c);return false;};
  window.onunhandledrejection=function(e){errorLog("REJECT "+(e&&e.reason?String(e.reason):"unknown"));};
  window.__SD_POTOKEN_DIAG_V32__=true;
  log("V32_WRAPPER_READY");
})();
</script>'''
    head = re.search(r"<head\b[^>]*>", html, re.IGNORECASE)
    if not head:
        raise SystemExit("BotGuard HTML has no <head> element; refusing unsafe wrapper insertion")
    html = html[:head.end()] + wrapper + html[head.end():]
    encoded = json.dumps(html, ensure_ascii=True)
    source = source[:html_match.start("literal")] + encoded + source[html_match.end("literal"):]
    print("1. HTML wrapper installed: fetch + XHR + sendBeacon + console + Function + JS errors")
else:
    print("1. HTML wrapper already present; preserved")

# 2) Add a single safe JavaScript bridge registration at the actual WebView setup call.
bridge_already_registered = bool(re.search(
    r'const-string\s+\w+,\s*"PoTokenWebView"[\s\S]{0,500}?addJavascriptInterface',
    source
))
if not bridge_already_registered:
    setup_re = re.compile(
        r'(?m)^(?P<indent>\s*)invoke-virtual(?:/range)?\s+\{(?P<args>[^}]+)\},\s*'
        r'(?P<owner>L[^;]+;)->set(?:WebView|WebChrome)Client\('
    )
    setup_matches = list(setup_re.finditer(source))
    if not setup_matches:
        raise SystemExit("Cannot locate WebView setWebViewClient/setWebChromeClient call for bridge registration")
    setup = setup_matches[0]
    method_start = source.rfind(".method ", 0, setup.start())
    method_end_match = re.search(r"(?m)^\.end method\s*$", source[setup.end():])
    if method_start < 0 or method_end_match is None:
        raise SystemExit("Cannot identify complete WebView setup method")
    method_end = setup.end() + method_end_match.end()
    method = source[method_start:method_end]
    header = method[:method.find("\n")]
    if re.search(r"\bstatic\b", header):
        raise SystemExit("WebView setup method is static; cannot safely register this as the JS bridge")
    directive = re.search(r"(?m)^\s*\.(locals|registers)\s+(\d+)\s*$", method)
    if not directive:
        raise SystemExit("WebView setup method has no .locals/.registers directive")
    count = int(directive.group(2))
    scratch = f"v{count}"
    method = method[:directive.start(2)] + str(count + 1) + method[directive.end(2):]
    # Re-find the setup call after updating the register directive.
    local_setup = setup.start() - method_start
    call_end = method.find("\n", local_setup)
    if call_end < 0:
        raise SystemExit("Cannot find end of WebView setup invocation")
    args = setup.group("args").split(",")
    receiver = args[0].strip()
    injected = (
        "\n" + setup.group("indent") + f"const-string {scratch}, \"PoTokenWebView\"\n"
        + setup.group("indent")
        + f"invoke-virtual {{{receiver}, p0, {scratch}}}, "
        + "Landroid/webkit/WebView;->addJavascriptInterface(Ljava/lang/Object;Ljava/lang/String;)V"
    )
    method = method[:call_end] + injected + method[call_end:]
    source = source[:method_start] + method + source[method_end:]
    print(f"2. JS interface registered after WebView setup ({receiver}, p0, {scratch})")
else:
    print("2. JS interface already registered; preserved")

# 3) Add file logging and the three JavascriptInterface callbacks.
field = ".field private static LOG_FILE:Ljava/io/File;\n"
if "LOG_FILE:Ljava/io/File;" not in source:
    first_method = re.search(r"(?m)^\.method\b", source)
    if not first_method:
        raise SystemExit("No method section found for LOG_FILE field")
    source = source[:first_method.start()] + field + source[first_method.start():]

required_methods = ("onJsFetch", "onJsLog", "onJsError")
for name in required_methods:
    matches = re.findall(rf"(?m)^\.method public final {name}\(", source)
    if len(matches) > 1:
        raise SystemExit(f"Duplicate {name} methods already exist: {len(matches)}")

methods = r'''
.method public static getLogFile()Ljava/io/File;
    .locals 2
    sget-object v0, Lcom/snaptube/extractor/pluginlib/youtube/potoken/PoTokenWebView;->LOG_FILE:Ljava/io/File;
    if-eqz v0, :create_file
    return-object v0
    :create_file
    :try_start_0
    new-instance v0, Ljava/io/File;
    const-string v1, "/storage/emulated/0/Android/data/com.snapdragon.customer/files/PoToken.log"
    invoke-direct {v0, v1}, Ljava/io/File;-><init>(Ljava/lang/String;)V
    invoke-virtual {v0}, Ljava/io/File;->getParentFile()Ljava/io/File;
    move-result-object v1
    if-eqz v1, :cache_file
    invoke-virtual {v1}, Ljava/io/File;->mkdirs()Z
    :cache_file
    sput-object v0, Lcom/snaptube/extractor/pluginlib/youtube/potoken/PoTokenWebView;->LOG_FILE:Ljava/io/File;
    return-object v0
    :try_end_0
    .catchall {:try_start_0 .. :try_end_0} :catchall_0
    :catchall_0
    move-exception v0
    const/4 v0, 0x0
    return-object v0
.end method

.method public static appendLog(Ljava/lang/String;)V
    .locals 3
    :try_start_0
    invoke-static {}, Lcom/snaptube/extractor/pluginlib/youtube/potoken/PoTokenWebView;->getLogFile()Ljava/io/File;
    move-result-object v0
    if-eqz v0, :done
    new-instance v1, Ljava/io/FileOutputStream;
    const/4 v2, 0x1
    invoke-direct {v1, v0, v2}, Ljava/io/FileOutputStream;-><init>(Ljava/io/File;Z)V
    invoke-virtual {p0}, Ljava/lang/String;->getBytes()[B
    move-result-object v2
    invoke-virtual {v1, v2}, Ljava/io/FileOutputStream;->write([B)V
    invoke-virtual {v1}, Ljava/io/FileOutputStream;->close()V
    :done
    :try_end_0
    .catchall {:try_start_0 .. :try_end_0} :catchall_0
    return-void
    :catchall_0
    move-exception v0
    return-void
.end method

.method public final onJsFetch(Ljava/lang/String;ILjava/lang/String;)V
    .locals 2
    .annotation runtime Landroid/webkit/JavascriptInterface;
    .end annotation
    new-instance v0, Ljava/lang/StringBuilder;
    invoke-direct {v0}, Ljava/lang/StringBuilder;-><init>()V
    const-string v1, "FETCH url="
    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v0, p1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    const-string v1, " status="
    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v0, p2}, Ljava/lang/StringBuilder;->append(I)Ljava/lang/StringBuilder;
    const-string v1, " body="
    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v0, p3}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    const-string v1, "\n"
    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v0}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;
    move-result-object v0
    invoke-static {v0}, Lcom/snaptube/extractor/pluginlib/youtube/potoken/PoTokenWebView;->appendLog(Ljava/lang/String;)V
    return-void
.end method

.method public final onJsLog(Ljava/lang/String;)V
    .locals 2
    .annotation runtime Landroid/webkit/JavascriptInterface;
    .end annotation
    new-instance v0, Ljava/lang/StringBuilder;
    invoke-direct {v0}, Ljava/lang/StringBuilder;-><init>()V
    const-string v1, "JSLOG "
    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v0, p1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    const-string v1, "\n"
    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v0}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;
    move-result-object v0
    invoke-static {v0}, Lcom/snaptube/extractor/pluginlib/youtube/potoken/PoTokenWebView;->appendLog(Ljava/lang/String;)V
    return-void
.end method

.method public final onJsError(Ljava/lang/String;)V
    .locals 2
    .annotation runtime Landroid/webkit/JavascriptInterface;
    .end annotation
    new-instance v0, Ljava/lang/StringBuilder;
    invoke-direct {v0}, Ljava/lang/StringBuilder;-><init>()V
    const-string v1, "JSERROR "
    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v0, p1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    const-string v1, "\n"
    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v0}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;
    move-result-object v0
    invoke-static {v0}, Lcom/snaptube/extractor/pluginlib/youtube/potoken/PoTokenWebView;->appendLog(Ljava/lang/String;)V
    return-void
.end method
'''
# Replace any pre-existing callbacks, then append exactly one helper/callback set.
for name, signature in (
    ("onJsFetch", r"\(Ljava/lang/String;ILjava/lang/String;\)V"),
    ("onJsLog", r"\(Ljava/lang/String;\)V"),
    ("onJsError", r"\(Ljava/lang/String;\)V"),
):
    pattern = re.compile(rf"(?ms)^\.method public final {name}{signature}\s*\n.*?^\.end method\s*$")
    found = list(pattern.finditer(source))
    if len(found) > 1:
        raise SystemExit(f"Multiple existing {name} definitions; refusing ambiguous replacement")
    if found:
        source = source[:found[0].start()] + source[found[0].end():]

# Remove stale helper definitions from a partial prior run before adding the canonical pair.
for name, signature in (("getLogFile", r"\(\)Ljava/io/File;"), ("appendLog", r"\(Ljava/lang/String;\)V")):
    pattern = re.compile(rf"(?ms)^\.method public static {name}{signature}\s*\n.*?^\.end method\s*$")
    found = list(pattern.finditer(source))
    if len(found) > 1:
        raise SystemExit(f"Multiple existing {name} definitions; refusing ambiguous replacement")
    if found:
        source = source[:found[0].start()] + source[found[0].end():]

last_end = source.rfind(".end method")
if last_end < 0:
    raise SystemExit("No method terminator found for callback insertion")
insert_at = last_end + len(".end method")
source = source[:insert_at] + "\n" + methods + source[insert_at:]

# 4) Verify the generated class structure before writing it back.
checks = (
    "getLogFile()Ljava/io/File;",
    "appendLog(Ljava/lang/String;)V",
    "onJsFetch(Ljava/lang/String;ILjava/lang/String;)V",
    "onJsLog(Ljava/lang/String;)V",
    "onJsError(Ljava/lang/String;)V",
    "/storage/emulated/0/Android/data/com.snapdragon.customer/files/PoToken.log",
    "window.__SD_POTOKEN_DIAG_V32__",
    "XMLHttpRequest",
    "sendBeacon",
    "NEW_FUNCTION len=",
    "window.onerror",
)
missing = [item for item in checks if item not in source]
if missing:
    raise SystemExit("v32 verification failed: " + ", ".join(missing))
for name in required_methods:
    if len(re.findall(rf"(?m)^\.method public final {name}\(", source)) != 1:
        raise SystemExit(f"v32 verification failed: expected one {name} method")
if source.count(".annotation runtime Landroid/webkit/JavascriptInterface;") < 3:
    raise SystemExit("v32 verification failed: JavascriptInterface annotations missing")

target.write_text(source, encoding="utf-8")
print("v32 instrumentation installed:")
print("  - JS bridge callbacks: onJsFetch / onJsLog / onJsError")
print("  - HTML wrappers: fetch / XMLHttpRequest / sendBeacon / console / Function / errors")
print("  - Log file: /storage/emulated/0/Android/data/com.snapdragon.customer/files/PoToken.log")
PY

# Fix setBlockNetworkLoads: analyze the complete enclosing method and patch the closest register assignment.
python3 - "$WORK_DIR" <<'PY'
from pathlib import Path
import re
import sys

root = Path(sys.argv[1])
files = sorted(root.glob("smali*/com/snaptube/extractor/pluginlib/youtube/potoken/PoTokenWebView.smali"))
if len(files) != 1:
    raise SystemExit(f"Expected exactly one PoTokenWebView.smali, found {len(files)}")

target = files[0]
source = target.read_text(encoding="utf-8")
invoke_re = re.compile(
    r'invoke-virtual\s+\{p1,\s*(v\d+)\},\s*Landroid/webkit/WebSettings;->setBlockNetworkLoads\(Z\)V'
)
invocations = list(invoke_re.finditer(source))
print("=" * 60)
print("DIAG v2: setBlockNetworkLoads analysis")
print("=" * 60)
print(f"PoTokenWebView: {target}")
print(f"setBlockNetworkLoads invocations: {len(invocations)}")
if len(invocations) != 1:
    raise SystemExit(f"Expected exactly one exact setBlockNetworkLoads invocation, found {len(invocations)}")

invoke = invocations[0]
reg = invoke.group(1)
method_start = source.rfind(".method ", 0, invoke.start())
method_end_match = re.search(r"(?m)^\.end method\s*$", source[invoke.end():])
if method_start < 0 or method_end_match is None:
    raise SystemExit("Could not identify the complete enclosing method")
method_end = invoke.end() + method_end_match.end()
method = source[method_start:method_end]
relative_invoke = invoke.start() - method_start

print(f"Target register: {reg}")
print("Complete enclosing method:")
print(method)

const_re = re.compile(
    rf'const/(?:4|16|high16)\s+{re.escape(reg)},\s*(0x[0-9a-fA-F]+|[0-9]+)'
)
assignments = [
    match for match in const_re.finditer(method)
    if match.start() < relative_invoke
]
print(f"Assignments to {reg} before invocation: {len(assignments)}")
for index, match in enumerate(assignments):
    print(f"  [{index}] {match.group(0)!r} at method offset {match.start()}")

if not assignments:
    raise SystemExit(f"MANUAL REVIEW REQUIRED: no const assignment to {reg} before setBlockNetworkLoads")

closest = assignments[-1]
value_text = closest.group(1)
value = int(value_text, 16) if value_text.lower().startswith("0x") else int(value_text, 10)
if value == 0:
    print(f"Already fixed: closest preceding assignment is {closest.group(0)!r}; no edit needed.")
elif value == 1:
    old = closest.group(0)
    new = old[:old.rfind(value_text)] + "0x0"
    updated_method = method[:closest.start()] + new + method[closest.end():]
    updated_source = source[:method_start] + updated_method + source[method_end:]
    target.write_text(updated_source, encoding="utf-8")
    print(f"Patched closest preceding assignment: {old!r} -> {new!r}")
else:
    raise SystemExit(f"Unexpected boolean value for {reg}: {value_text!r}; refusing automatic patch")

print("DIAG v2 complete")
PY

# Fix setJavaScriptEnabled: ensure JavaScript is enabled for BotGuard
python3 - "$WORK_DIR" <<'PY'
from pathlib import Path
import re, sys

root = Path(sys.argv[1])
files = list(root.glob("smali*/com/snaptube/extractor/pluginlib/youtube/potoken/PoTokenWebView.smali"))
if len(files) != 1:
    raise SystemExit(f"Expected exactly one PoTokenWebView.smali, found {len(files)}")

target = files[0]
source = target.read_text(encoding="utf-8")

invoke_re = re.compile(
    r'invoke-virtual\s+\{p1,\s*(v\d+)\},\s*Landroid/webkit/WebSettings;->setJavaScriptEnabled\(Z\)V'
)
invoke_match = invoke_re.search(source)
if not invoke_match:
    raise SystemExit("setJavaScriptEnabled invoke not found")

reg = invoke_match.group(1)
pos = invoke_match.start()
print(f"Found setJavaScriptEnabled using register: {reg}")

method_start = source.rfind('.method ', 0, pos)
method_end = source.find('.end method', pos)
if method_start < 0 or method_end < 0:
    raise SystemExit("Could not identify enclosing setJavaScriptEnabled method")

method = source[method_start:method_end]
method_header = method.split('\n')[0]
print(f"Method: {method_header}")
pos_in_method = pos - method_start

const_re = re.compile(rf'const/(?:4|16|high16)\s+{re.escape(reg)},\s*(0x[0-9a-fA-F]+)')
consts = list(const_re.finditer(method))
print(f"Found {len(consts)} const assignments for {reg} in method")

before = [c for c in consts if c.start() < pos_in_method]
if not before:
    print("=== NO CONST FOUND — PRINTING METHOD ===")
    print(method)
    raise SystemExit(f"Cannot find const for {reg} before setJavaScriptEnabled")

closest = before[-1]
value = closest.group(1).lower()
print(f"Closest const: {closest.group(0)} (value: {value})")

if value in ('0x1', '1'):
    print("Already TRUE — no change needed")
elif value == '0x0':
    old = closest.group(0)
    new = old[:-3] + '0x1'
    new_method = method[:closest.start()] + new + method[closest.end():]
    new_source = source[:method_start] + new_method + source[method_end:]
    target.write_text(new_source, encoding='utf-8')
    print(f"FIXED: {old} → {new}")
else:
    raise SystemExit(f"Unexpected value: {value}")

print("=" * 60)
print("setJavaScriptEnabled fix applied and verified")
print("=" * 60)
PY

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

# v28 trigger: 2026-12-19T02:00:56Z
# v28 retry: 2026-12-19T18:37:40Z
# v29 publish trigger: 2026-12-19T19:15:00Z
# v30 publish trigger: 2026-12-19T19:41:30Z
# v31 publish trigger: file-based PoToken diagnostics

# v32 trigger: 2026-12-19T20:00:00Z
