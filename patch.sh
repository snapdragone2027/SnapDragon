#!/usr/bin/env bash
set -euo pipefail
APK="${APK_PATH:-base.apk}"
WORK_DIR="apk_work"
OUT_APK="unsigned_snapdragon.apk"
NEW_NAME="سناب دراغون"

test -f "$APK" || { echo "Missing APK: $APK"; exit 1; }
rm -rf "$WORK_DIR"
apktool d "$APK" -o "$WORK_DIR" -f

# Keep the About screen focused: retain its toolbar and the existing updater row only.
python3 - "$WORK_DIR" <<'PY'
import pathlib, sys, xml.etree.ElementTree as ET
root = pathlib.Path(sys.argv[1])
p = root / "res/layout/activity_me_about.xml"
if not p.exists():
    raise SystemExit("About layout not found; refusing to build")
ET.register_namespace("android", "http://schemas.android.com/apk/res/android")
ET.register_namespace("app", "http://schemas.android.com/apk/res-auto")
A = "{http://schemas.android.com/apk/res/android}"
C = "{http://schemas.android.com/apk/res-auto}"
tree = ET.parse(str(p))
layout = tree.getroot()
def find_id(name):
    for node in layout.iter():
        if node.get(A + "id") == "@id/" + name:
            return node
    raise SystemExit("Required About view missing: " + name)
find_id("me_about_top_container").set(A + "visibility", "gone")
find_id("me_about_feature_group").set(A + "visibility", "gone")
find_id("me_about_bottom_container").set(A + "visibility", "gone")
mid = find_id("me_about_mid_container")
mid.set(C + "layout_constraintTop_toBottomOf", "@id/toolbar")
mid.attrib.pop(C + "layout_constraintBottom_toTopOf", None)
mid.attrib.pop(C + "layout_constraintVertical_bias", None)
mid.set(A + "layout_marginTop", "24dp")
# Fail closed if any non-updater content container was not hidden.
for name in ("me_about_top_container", "me_about_feature_group", "me_about_bottom_container"):
    if find_id(name).get(A + "visibility") != "gone":
        raise SystemExit("About cleanup verification failed: " + name)
tree.write(str(p), encoding="utf-8", xml_declaration=True)
print("About screen reduced to toolbar and the native SnapDragon update row.")
PY


PATCH_FILE="${PATCH_FILE:-SNAPDRAGON_AD_REMOVAL_INTEGRATED.patch}"
test -f "$PATCH_FILE" || { echo "Missing integrated ad-removal patch: $PATCH_FILE" >&2; exit 1; }

# Validate every Smali hunk before changing the decoded APK.
patch --dry-run --batch --forward --fuzz=3 -p1 -d "$WORK_DIR" < "$PATCH_FILE"
patch --batch --forward --fuzz=3 -p1 -d "$WORK_DIR" < "$PATCH_FILE"
echo "Integrated SnapDragon ad-removal patch applied."

# Enable the existing About > Update row and expose its localized label.
INTERNAL_UPDATE_PATCH="${INTERNAL_UPDATE_PATCH:-SNAPDRAGON_INTERNAL_UPDATE_BUTTON.patch}"
test -f "$INTERNAL_UPDATE_PATCH" || { echo "Missing internal update UI patch: $INTERNAL_UPDATE_PATCH" >&2; exit 1; }
patch --dry-run --batch --forward --fuzz=0 -p1 -d "$WORK_DIR" < "$INTERNAL_UPDATE_PATCH"
patch --batch --forward --fuzz=0 -p1 -d "$WORK_DIR" < "$INTERNAL_UPDATE_PATCH"
echo "Existing About > Update row enabled."

# Place the About refresh after Z0() and all onCreate initialization.
python3 - "$WORK_DIR" <<'PY'
import pathlib, re, sys
p = pathlib.Path(sys.argv[1]) / "smali_classes4/com/snaptube/premium/user/activity/MeAboutActivity.smali"
src = p.read_text(encoding="utf-8")
pattern = r'(?ms)^\.method public onCreate\(Landroid/os/Bundle;\)V\n.*?^\.end method'
m = re.search(pattern, src)
if not m:
    raise SystemExit("MeAboutActivity.onCreate not found; refusing to build")
method = m.group(0)
if "MeAboutActivity;->Z0()V" not in method:
    raise SystemExit("Expected Z0() initialization not found; refusing to build")
if "MeAboutActivity;->m1()V" in method:
    raise SystemExit("m1() already exists in onCreate; refusing duplicate insertion")
lines = method.splitlines()
positions = [i for i, line in enumerate(lines) if line.strip() == "return-void"]
if len(positions) != 1:
    raise SystemExit(f"Expected one onCreate return-void; found {len(positions)}")
i = positions[0]
lines[i:i] = [
    "    # Refresh update row after Z0() has initialized its loading state.",
    "    invoke-virtual {p0}, Lcom/snaptube/premium/user/activity/MeAboutActivity;->m1()V"
]
method = "\n".join(lines)
src = src[:m.start()] + method + src[m.end():]
p.write_text(src, encoding="utf-8")
print("About update row refresh placed after Z0() and onCreate initialization.")
PY
# Remove the vendor updater from About and route the existing row to our native updater.
python3 - "$WORK_DIR" <<'PY'
import pathlib, re, sys
root = pathlib.Path(sys.argv[1])
about = root / "smali_classes4/com/snaptube/premium/user/activity/MeAboutActivity.smali"
src = about.read_text(encoding="utf-8")
def replace_method(source, signature, replacement, label):
    source, count = re.subn(signature, replacement, source)
    if count != 1:
        raise SystemExit(f"Expected exactly one {label}, found {count}; refusing to build")
    return source
src = replace_method(src, r'(?ms)^\.method public final Z0\(\)V\n.*?^\.end method',
    ".method public final Z0()V\n    .locals 0\n    return-void\n.end method", "vendor startup update check")
src = replace_method(src, r'(?ms)^\.method public final c1\(\)V\n.*?^\.end method',
    ".method public final c1()V\n    .locals 0\n    return-void\n.end method", "vendor manual update check")
# Do not display a false "up to date" status before the user checks GitHub.
m1 = re.search(r'(?ms)^\.method public final m1\(\)V\n.*?^\.end method', src)
if not m1:
    raise SystemExit("About row initializer m1() not found")
m1_text = m1.group(0)
m1_text, changed = re.subn(r'const/4 v3, 0x0', 'const/16 v3, 0x8', m1_text, count=1)
if changed != 1:
    raise SystemExit("Could not hide initial up-to-date label")
src = src[:m1.start()] + m1_text + src[m1.end():]
replacement = (
    ".method public static final n1(Lcom/snaptube/premium/user/activity/MeAboutActivity;Landroid/view/View;)Lo/kib;\n"
    "    .locals 1\n"
    "    invoke-static {p0}, Lcom/snaptube/premium/updater/GitHubUpdater;->start(Landroid/app/Activity;)V\n"
    "    sget-object v0, Lo/kib;->a:Lo/kib;\n"
    "    return-object v0\n"
    ".end method"
)
src = replace_method(src, r'(?ms)^\.method public static final n1\(Lcom/snaptube/premium/user/activity/MeAboutActivity;Landroid/view/View;\)Lo/kib;\n.*?^\.end method',
    replacement, "About update button callback")
about.write_text(src, encoding="utf-8")

# Permit Android's confirmed package-installer flow and register its result receiver.
manifest = root / "AndroidManifest.xml"
xml = manifest.read_text(encoding="utf-8")
if "android.permission.REQUEST_INSTALL_PACKAGES" not in xml:
    xml = re.sub(r'(<application\b)', lambda m: '    <uses-permission android:name="android.permission.REQUEST_INSTALL_PACKAGES" />\n' + m.group(1), xml, count=1)
receiver = '    <receiver android:name="com.snaptube.premium.updater.GitHubUpdater$InstallResultReceiver" android:exported="false" />\n'
if "GitHubUpdater$InstallResultReceiver" not in xml:
    xml = xml.replace("</application>", receiver + "</application>", 1)
if "REQUEST_INSTALL_PACKAGES" not in xml or "GitHubUpdater$InstallResultReceiver" not in xml:
    raise SystemExit("Updater manifest registration failed; refusing to build")
manifest.write_text(xml, encoding="utf-8")
print("About > Update now calls the native GitHub updater; vendor updater routes are disabled.")
# Keep the package version consistent with the existing release workflow.
meta = root / "apktool.yml"
if not meta.exists():
    raise SystemExit("apktool.yml not found; refusing to build")
ys = meta.read_text(encoding="utf-8")
matches = list(re.finditer(r"(?m)^(\s*versionCode:\s*)(['\"]?)(\d+)(['\"]?)\s*$", ys))
if len(matches) != 1:
    raise SystemExit(f"Expected one numeric versionCode in apktool.yml; found {len(matches)}")
match = matches[0]
current = int(match.group(3))
if current not in (76571501, 76571502, 76571506):
    raise SystemExit(f"Unexpected source versionCode {current}; refusing to build under v76571508")
ys = ys[:match.start(3)] + "76571508" + ys[match.end(3):]
ys, vn_count = re.subn(r'(?m)^([ ]*versionName:).*
if vn_count != 1:
    raise SystemExit("Expected one versionName in apktool.yml")
meta.write_text(ys, encoding="utf-8")
print("About update now uses the native SnapDragon GitHub updater.")
PY

# Attach the existing About row listener during page creation, independent of update callbacks.
python3 - "$WORK_DIR" <<'PY'
import pathlib, re, sys
p = pathlib.Path(sys.argv[1]) / "smali_classes4/com/snaptube/premium/user/activity/MeAboutActivity.smali"
src = p.read_text(encoding="utf-8")
pattern = r'(?ms)^\.method public onCreate\(Landroid/os/Bundle;\)V\n.*?^\.end method'
m = re.search(pattern, src)
if not m:
    raise SystemExit("MeAboutActivity.onCreate not found; refusing to build")
method = m.group(0)
if "MeAboutActivity;->m1()V" not in method:
    lines = method.splitlines()
    positions = [i for i, line in enumerate(lines) if line.strip() == "return-void"]
    if len(positions) != 1:
        raise SystemExit(f"Expected one onCreate return-void; found {len(positions)}")
    i = positions[0]
    lines[i:i] = [
        "    # Attach SnapDragon GitHub update action after view initialization.",
        "    invoke-virtual {p0}, Lcom/snaptube/premium/user/activity/MeAboutActivity;->m1()V"
    ]
    method = "\n".join(lines)
    src = src[:m.start()] + method + src[m.end():]
    p.write_text(src, encoding="utf-8")
print("About update row listener attached without waiting for vendor updater.")
PY

# Keep the normal video-format/download callback running instead of redirecting
# DOWNLOAD_CHOOSE_FORMAT into the vendor's cross-package migration/install flow.
python3 - "$WORK_DIR" <<'PY'
import pathlib, re, sys
root = pathlib.Path(sys.argv[1])
path = root / "smali_classes4/com/snaptube/premium/utils/AppCoordinatorUtil.smali"
if not path.exists():
    raise SystemExit("AppCoordinatorUtil Smali not found; refusing to build")
src = path.read_text(encoding="utf-8")
sig = (r'(?ms)^\.method public static final s\('
       r'Landroid/app/Activity;Ljava/lang/String;Ljava/lang/String;'
       r'Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;Lo/z84;\)Z\n'
       r'.*?^\.end method')
replacement = (
    ".method public static final s(Landroid/app/Activity;Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;Lo/z84;)Z\n"
    "    .locals 1\n"
    "    invoke-interface {p6}, Lo/z84;->invoke()Ljava/lang/Object;\n"
    "    const/4 v0, 0x0\n"
    "    return v0\n"
    ".end method"
)
src, count = re.subn(sig, replacement, src)
if count != 1:
    raise SystemExit(f"Expected exactly one DOWNLOAD_CHOOSE_FORMAT coordinator method, found {count}; refusing to build")
path.write_text(src, encoding="utf-8")
print("Disabled vendor package migration for DOWNLOAD_CHOOSE_FORMAT; normal download callback is preserved.")
PY


# Disable app-owned splash ad entry points and cross-promotion guide placements.
python3 - "$WORK_DIR" <<'PY'
import json, pathlib, re, sys
root = pathlib.Path(sys.argv[1])

guide = root / "assets/ads_guide.json"
if not guide.exists():
    raise SystemExit("ads_guide.json not found; refusing to build")
data = json.loads(guide.read_text(encoding="utf-8"))
disabled = 0
for item in data.get("data", []):
    value = item.get("value")
    if isinstance(value, dict) and value.get("enabled") is True:
        value["enabled"] = False
        disabled += 1
if disabled < 1:
    raise SystemExit("No enabled ad-guide placements found; refusing to build")
guide.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")

def replace_method(path, signature, replacement, label):
    p = root / path
    if not p.exists():
        raise SystemExit(f"{label} Smali not found; refusing to build")
    src = p.read_text(encoding="utf-8")
    src, count = re.subn(signature, replacement, src)
    if count != 1:
        raise SystemExit(f"Expected exactly one {label} method, found {count}; refusing to build")
    p.write_text(src, encoding="utf-8")

replace_method(
    "smali_classes4/com/snaptube/premium/ads/splash/HotSplashAdManager.smali",
    r'(?ms)^\.method public static final p\(\)Z\n.*?^\.end method',
    ".method public static final p()Z\n    .locals 1\n    const/4 v0, 0x0\n    return v0\n.end method",
    "hot-splash eligibility"
)
replace_method(
    "smali_classes4/com/snaptube/premium/ads/SplashAdManager.smali",
    r'(?ms)^\.method public z0\(\)Z\n.*?^\.end method',
    ".method public z0()Z\n    .locals 1\n    const/4 v0, 0x0\n    return v0\n.end method",
    "startup-splash eligibility"
)
print(f"Disabled {disabled} ad-guide placements and both app-owned splash entry points.")
PY


OWNER_AD_ENDPOINTS_PATCH="${OWNER_AD_ENDPOINTS_PATCH:-SNAPDRAGON_OWNER_AD_ENDPOINTS_DISABLE.patch}"
test -f "$OWNER_AD_ENDPOINTS_PATCH" || { echo "Missing SnapDragon owner ad-endpoint patch: $OWNER_AD_ENDPOINTS_PATCH" >&2; exit 1; }
patch --dry-run --batch --forward --fuzz=0 -p1 -d "$WORK_DIR" < "$OWNER_AD_ENDPOINTS_PATCH"
patch --batch --forward --fuzz=0 -p1 -d "$WORK_DIR" < "$OWNER_AD_ENDPOINTS_PATCH"
echo "Legacy ad service endpoints disabled."

# Guard the ad-removal pass against regressions in ordinary downloads.
python3 scripts/validate-ad-removal.py "$WORK_DIR"

python3 - "$WORK_DIR" "$NEW_NAME" <<'PY'
import pathlib, re, sys
root = pathlib.Path(sys.argv[1])
label = sys.argv[2]
for p in root.glob("res/**/strings.xml"):
    s = p.read_text(encoding="utf-8")
    for key in ("app_name", "appName", "application_name", "launcher_name", "app_label"):
        s = re.sub(r'(<string name="' + re.escape(key) + r'"[^>]*>)[^<]*(</string>)',
                   lambda m: m.group(1) + label + m.group(2), s)
    p.write_text(s, encoding="utf-8")
manifest = root / "AndroidManifest.xml"
s = manifest.read_text(encoding="utf-8")
s = re.sub(r'(android:label=")(?!@string/)[^"]*(")',
           lambda m: m.group(1) + label + m.group(2), s)
manifest.write_text(s, encoding="utf-8")
PY

apktool b "$WORK_DIR" -o "$OUT_APK"

# Compile the small native updater into an additional multidex file.
ANDROID_JAR="$ANDROID_HOME/platforms/android-35/android.jar"
test -f "$ANDROID_JAR" || { echo "Missing Android platform jar: $ANDROID_JAR" >&2; exit 1; }
UPDATER_CLASSES="updater_classes"
UPDATER_DEX="updater_dex"
rm -rf "$UPDATER_CLASSES" "$UPDATER_DEX"
mkdir -p "$UPDATER_CLASSES" "$UPDATER_DEX"
javac -source 8 -target 8 -classpath "$ANDROID_JAR" -d "$UPDATER_CLASSES" updater/GitHubUpdater.java
d8 --lib "$ANDROID_JAR" --min-api 21 --output "$UPDATER_DEX" "$UPDATER_CLASSES"/com/snaptube/premium/updater/*.class
DEX_COUNT=$(find "$WORK_DIR" -maxdepth 1 -type d -name 'smali*' | wc -l | tr -d ' ')
NEXT_DEX=$((DEX_COUNT + 1))
cp "$UPDATER_DEX/classes.dex" "classes${NEXT_DEX}.dex"
(
  cd "$(dirname "$OUT_APK")"
  zip -q "$(basename "$OUT_APK")" "classes${NEXT_DEX}.dex"
)
rm -f "classes${NEXT_DEX}.dex"
echo "Native GitHub updater added as classes${NEXT_DEX}.dex."
echo "Built $OUT_APK"
, lambda m: m.group(1) + " 7.65.1.76571508", ys, count=1)
if vn_count != 1:
    raise SystemExit("Expected one versionName in apktool.yml")
meta.write_text(ys, encoding="utf-8")
print("About update now uses the native SnapDragon GitHub updater.")
PY

# Attach the existing About row listener during page creation, independent of update callbacks.
python3 - "$WORK_DIR" <<'PY'
import pathlib, re, sys
p = pathlib.Path(sys.argv[1]) / "smali_classes4/com/snaptube/premium/user/activity/MeAboutActivity.smali"
src = p.read_text(encoding="utf-8")
pattern = r'(?ms)^\.method public onCreate\(Landroid/os/Bundle;\)V\n.*?^\.end method'
m = re.search(pattern, src)
if not m:
    raise SystemExit("MeAboutActivity.onCreate not found; refusing to build")
method = m.group(0)
if "MeAboutActivity;->m1()V" not in method:
    lines = method.splitlines()
    positions = [i for i, line in enumerate(lines) if line.strip() == "return-void"]
    if len(positions) != 1:
        raise SystemExit(f"Expected one onCreate return-void; found {len(positions)}")
    i = positions[0]
    lines[i:i] = [
        "    # Attach SnapDragon GitHub update action after view initialization.",
        "    invoke-virtual {p0}, Lcom/snaptube/premium/user/activity/MeAboutActivity;->m1()V"
    ]
    method = "\n".join(lines)
    src = src[:m.start()] + method + src[m.end():]
    p.write_text(src, encoding="utf-8")
print("About update row listener attached without waiting for vendor updater.")
PY

# Keep the normal video-format/download callback running instead of redirecting
# DOWNLOAD_CHOOSE_FORMAT into the vendor's cross-package migration/install flow.
python3 - "$WORK_DIR" <<'PY'
import pathlib, re, sys
root = pathlib.Path(sys.argv[1])
path = root / "smali_classes4/com/snaptube/premium/utils/AppCoordinatorUtil.smali"
if not path.exists():
    raise SystemExit("AppCoordinatorUtil Smali not found; refusing to build")
src = path.read_text(encoding="utf-8")
sig = (r'(?ms)^\.method public static final s\('
       r'Landroid/app/Activity;Ljava/lang/String;Ljava/lang/String;'
       r'Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;Lo/z84;\)Z\n'
       r'.*?^\.end method')
replacement = (
    ".method public static final s(Landroid/app/Activity;Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;Lo/z84;)Z\n"
    "    .locals 1\n"
    "    invoke-interface {p6}, Lo/z84;->invoke()Ljava/lang/Object;\n"
    "    const/4 v0, 0x0\n"
    "    return v0\n"
    ".end method"
)
src, count = re.subn(sig, replacement, src)
if count != 1:
    raise SystemExit(f"Expected exactly one DOWNLOAD_CHOOSE_FORMAT coordinator method, found {count}; refusing to build")
path.write_text(src, encoding="utf-8")
print("Disabled vendor package migration for DOWNLOAD_CHOOSE_FORMAT; normal download callback is preserved.")
PY


# Disable app-owned splash ad entry points and cross-promotion guide placements.
python3 - "$WORK_DIR" <<'PY'
import json, pathlib, re, sys
root = pathlib.Path(sys.argv[1])

guide = root / "assets/ads_guide.json"
if not guide.exists():
    raise SystemExit("ads_guide.json not found; refusing to build")
data = json.loads(guide.read_text(encoding="utf-8"))
disabled = 0
for item in data.get("data", []):
    value = item.get("value")
    if isinstance(value, dict) and value.get("enabled") is True:
        value["enabled"] = False
        disabled += 1
if disabled < 1:
    raise SystemExit("No enabled ad-guide placements found; refusing to build")
guide.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")

def replace_method(path, signature, replacement, label):
    p = root / path
    if not p.exists():
        raise SystemExit(f"{label} Smali not found; refusing to build")
    src = p.read_text(encoding="utf-8")
    src, count = re.subn(signature, replacement, src)
    if count != 1:
        raise SystemExit(f"Expected exactly one {label} method, found {count}; refusing to build")
    p.write_text(src, encoding="utf-8")

replace_method(
    "smali_classes4/com/snaptube/premium/ads/splash/HotSplashAdManager.smali",
    r'(?ms)^\.method public static final p\(\)Z\n.*?^\.end method',
    ".method public static final p()Z\n    .locals 1\n    const/4 v0, 0x0\n    return v0\n.end method",
    "hot-splash eligibility"
)
replace_method(
    "smali_classes4/com/snaptube/premium/ads/SplashAdManager.smali",
    r'(?ms)^\.method public z0\(\)Z\n.*?^\.end method',
    ".method public z0()Z\n    .locals 1\n    const/4 v0, 0x0\n    return v0\n.end method",
    "startup-splash eligibility"
)
print(f"Disabled {disabled} ad-guide placements and both app-owned splash entry points.")
PY


OWNER_AD_ENDPOINTS_PATCH="${OWNER_AD_ENDPOINTS_PATCH:-SNAPDRAGON_OWNER_AD_ENDPOINTS_DISABLE.patch}"
test -f "$OWNER_AD_ENDPOINTS_PATCH" || { echo "Missing SnapDragon owner ad-endpoint patch: $OWNER_AD_ENDPOINTS_PATCH" >&2; exit 1; }
patch --dry-run --batch --forward --fuzz=0 -p1 -d "$WORK_DIR" < "$OWNER_AD_ENDPOINTS_PATCH"
patch --batch --forward --fuzz=0 -p1 -d "$WORK_DIR" < "$OWNER_AD_ENDPOINTS_PATCH"
echo "Legacy ad service endpoints disabled."

# Guard the ad-removal pass against regressions in ordinary downloads.
python3 scripts/validate-ad-removal.py "$WORK_DIR"

python3 - "$WORK_DIR" "$NEW_NAME" <<'PY'
import pathlib, re, sys
root = pathlib.Path(sys.argv[1])
label = sys.argv[2]
for p in root.glob("res/**/strings.xml"):
    s = p.read_text(encoding="utf-8")
    for key in ("app_name", "appName", "application_name", "launcher_name", "app_label"):
        s = re.sub(r'(<string name="' + re.escape(key) + r'"[^>]*>)[^<]*(</string>)',
                   lambda m: m.group(1) + label + m.group(2), s)
    p.write_text(s, encoding="utf-8")
manifest = root / "AndroidManifest.xml"
s = manifest.read_text(encoding="utf-8")
s = re.sub(r'(android:label=")(?!@string/)[^"]*(")',
           lambda m: m.group(1) + label + m.group(2), s)
manifest.write_text(s, encoding="utf-8")
PY

apktool b "$WORK_DIR" -o "$OUT_APK"

# Compile the small native updater into an additional multidex file.
ANDROID_JAR="$ANDROID_HOME/platforms/android-35/android.jar"
test -f "$ANDROID_JAR" || { echo "Missing Android platform jar: $ANDROID_JAR" >&2; exit 1; }
UPDATER_CLASSES="updater_classes"
UPDATER_DEX="updater_dex"
rm -rf "$UPDATER_CLASSES" "$UPDATER_DEX"
mkdir -p "$UPDATER_CLASSES" "$UPDATER_DEX"
javac -source 8 -target 8 -classpath "$ANDROID_JAR" -d "$UPDATER_CLASSES" updater/GitHubUpdater.java
d8 --lib "$ANDROID_JAR" --min-api 21 --output "$UPDATER_DEX" "$UPDATER_CLASSES"/com/snaptube/premium/updater/*.class
DEX_COUNT=$(find "$WORK_DIR" -maxdepth 1 -type d -name 'smali*' | wc -l | tr -d ' ')
NEXT_DEX=$((DEX_COUNT + 1))
cp "$UPDATER_DEX/classes.dex" "classes${NEXT_DEX}.dex"
(
  cd "$(dirname "$OUT_APK")"
  zip -q "$(basename "$OUT_APK")" "classes${NEXT_DEX}.dex"
)
rm -f "classes${NEXT_DEX}.dex"
echo "Native GitHub updater added as classes${NEXT_DEX}.dex."
echo "Built $OUT_APK"
