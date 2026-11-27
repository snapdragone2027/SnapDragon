#!/usr/bin/env bash
set -euo pipefail
APK="${APK_PATH:-base.apk}"
WORK_DIR="apk_work"
OUT_APK="unsigned_snapdragon.apk"
NEW_NAME="سناب دراغون"

test -f "$APK" || { echo "Missing APK: $APK"; exit 1; }
rm -rf "$WORK_DIR"
apktool d "$APK" -o "$WORK_DIR" -f

PATCH_FILE="${PATCH_FILE:-SNAPDRAGON_AD_REMOVAL_INTEGRATED.patch}"
test -f "$PATCH_FILE" || { echo "Missing integrated ad-removal patch: $PATCH_FILE" >&2; exit 1; }

# Validate every Smali hunk before changing the decoded APK.
patch --dry-run --batch --forward --fuzz=3 -p1 -d "$WORK_DIR" < "$PATCH_FILE"
patch --batch --forward --fuzz=3 -p1 -d "$WORK_DIR" < "$PATCH_FILE"
echo "Integrated SnapDragon ad-removal patch applied."

# Prevent legacy migration routing from sending normal downloads to Snaptube installation.
python3 - "$WORK_DIR" <<'PY'
import pathlib, re, sys
root = pathlib.Path(sys.argv[1])
matches = list(root.glob("smali*/com/snaptube/premium/utils/AppCoordinatorUtil.smali"))
if len(matches) != 1:
    raise SystemExit(f"Expected one AppCoordinatorUtil.smali; found {len(matches)}")
p = matches[0]
s = p.read_text(encoding="utf-8")
sig = r'(?ms)^\.method public static final s\(Landroid/app/Activity;Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;Lo/z84;\)Z\n.*?^\.end method'
replacement = (".method public static final s(Landroid/app/Activity;Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;Lo/z84;)Z\n"
               "    .locals 1\n"
               "    invoke-interface {p6}, Lo/z84;->invoke()Ljava/lang/Object;\n"
               "    const/4 v0, 0x0\n"
               "    return v0\n"
               ".end method")
s, count = re.subn(sig, replacement, s)
if count != 1:
    raise SystemExit(f"Expected one AppCoordinatorUtil migration method; found {count}")
p.write_text(s, encoding="utf-8")
print("Legacy migration redirect disabled; original download callback retained.")
PY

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
if not re.search(r'(?m)^    return-void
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

# Remove the stock self-upgrade entry points without touching download/install flows.
python3 - "$WORK_DIR" <<'PY'
import pathlib, re, sys
root = pathlib.Path(sys.argv[1])
manifest = root / "AndroidManifest.xml"
s = manifest.read_text(encoding="utf-8")
s, _ = re.subn(
    r'<receiver\b(?=[^>]*android:name="com\.snaptube\.premium\.selfupgrade\.CheckSelfUpgradeReceiver")[\s\S]*?</receiver>',
    '', s, flags=re.I)
for name in (
    "com.snaptube.premium.selfupgrade.force.ForceUpdateActivity",
    "com.snaptube.premium.selfupgrade.normal.NormalUpdateActivity",
    "com.snaptube.premium.selfupgrade.InstallNewPackageActivity",
):
    s, _ = re.subn(r'<activity\b(?=[^>]*android:name="' + re.escape(name) + r'")[^>]*/>', '', s)
if "com.snaptube.premium.selfupgrade." in s:
    raise SystemExit("Self-upgrade manifest component remains; refusing to build")
manifest.write_text(s, encoding="utf-8")

# Route the existing About > Update callback to the public SnapDragon APK.
about = root / "smali_classes4/com/snaptube/premium/user/activity/MeAboutActivity.smali"
if not about.exists():
    raise SystemExit("MeAboutActivity Smali not found; refusing to build")
src = about.read_text(encoding="utf-8")
sig = r'(?ms)^\.method public static final n1\(Lcom/snaptube/premium/user/activity/MeAboutActivity;Landroid/view/View;\)Lo/kib;\n.*?^\.end method'
replacement = (
    ".method public static final n1(Lcom/snaptube/premium/user/activity/MeAboutActivity;Landroid/view/View;)Lo/kib;\n"
    "    .locals 2\n"
    "    new-instance v0, Landroid/content/Intent;\n"
    "    const-string v1, \"android.intent.action.VIEW\"\n"
    "    invoke-direct {v0, v1}, Landroid/content/Intent;-><init>(Ljava/lang/String;)V\n"
    "    const-string v1, \"https://github.com/xo6000/SnapDragon-Releases/releases/latest/download/snapdragon_signed.apk\"\n"
    "    invoke-static {v1}, Landroid/net/Uri;->parse(Ljava/lang/String;)Landroid/net/Uri;\n"
    "    move-result-object v1\n"
    "    invoke-virtual {v0, v1}, Landroid/content/Intent;->setData(Landroid/net/Uri;)Landroid/content/Intent;\n"
    "    invoke-virtual {p0, v0}, Landroid/app/Activity;->startActivity(Landroid/content/Intent;)V\n"
    "    sget-object v0, Lo/kib;->a:Lo/kib;\n"
    "    return-object v0\n"
    ".end method"
)
src, count = re.subn(sig, replacement, src)
if count != 1:
    raise SystemExit(f"Expected one About update callback, found {count}; refusing to build")
about.write_text(src, encoding="utf-8")

# Apktool stores the decoded package version in apktool.yml, not AndroidManifest.xml.
# Update only the known source version; accept the target version for repeatable builds.
meta = root / "apktool.yml"
if not meta.exists():
    raise SystemExit("apktool.yml not found; refusing to build")
ys = meta.read_text(encoding="utf-8")
matches = list(re.finditer(r"(?m)^(\s*versionCode:\s*)(['\"]?)(\d+)(['\"]?)\s*$", ys))
if len(matches) != 1:
    candidates = [line.strip() for line in ys.splitlines() if "versionCode" in line]
    raise SystemExit(f"Expected one numeric versionCode in apktool.yml; found {len(matches)}. Candidates: {candidates!r}")
match = matches[0]
current = int(match.group(3))
if current in (76571501, 76571502):
    ys = ys[:match.start(3)] + "76571503" + ys[match.end(3):]
elif current != 76571503:
    raise SystemExit(f"Unexpected source versionCode {current}; refusing to publish under v76571503")
meta.write_text(ys, encoding="utf-8")
print(f"About > Update opens the latest public SnapDragon APK; versionCode is 76571503.")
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

apktool b "$WORK_DIR" -o "$OUT_APK"
echo "Built $OUT_APK"
, method):
    raise SystemExit("onCreate return-void not found; refusing to build")
method = re.sub(
    r'(?m)^    return-void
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

# Remove the stock self-upgrade entry points without touching download/install flows.
python3 - "$WORK_DIR" <<'PY'
import pathlib, re, sys
root = pathlib.Path(sys.argv[1])
manifest = root / "AndroidManifest.xml"
s = manifest.read_text(encoding="utf-8")
s, _ = re.subn(
    r'<receiver\b(?=[^>]*android:name="com\.snaptube\.premium\.selfupgrade\.CheckSelfUpgradeReceiver")[\s\S]*?</receiver>',
    '', s, flags=re.I)
for name in (
    "com.snaptube.premium.selfupgrade.force.ForceUpdateActivity",
    "com.snaptube.premium.selfupgrade.normal.NormalUpdateActivity",
    "com.snaptube.premium.selfupgrade.InstallNewPackageActivity",
):
    s, _ = re.subn(r'<activity\b(?=[^>]*android:name="' + re.escape(name) + r'")[^>]*/>', '', s)
if "com.snaptube.premium.selfupgrade." in s:
    raise SystemExit("Self-upgrade manifest component remains; refusing to build")
manifest.write_text(s, encoding="utf-8")

# Route the existing About > Update callback to the public SnapDragon APK.
about = root / "smali_classes4/com/snaptube/premium/user/activity/MeAboutActivity.smali"
if not about.exists():
    raise SystemExit("MeAboutActivity Smali not found; refusing to build")
src = about.read_text(encoding="utf-8")
sig = r'(?ms)^\.method public static final n1\(Lcom/snaptube/premium/user/activity/MeAboutActivity;Landroid/view/View;\)Lo/kib;\n.*?^\.end method'
replacement = (
    ".method public static final n1(Lcom/snaptube/premium/user/activity/MeAboutActivity;Landroid/view/View;)Lo/kib;\n"
    "    .locals 2\n"
    "    new-instance v0, Landroid/content/Intent;\n"
    "    const-string v1, \"android.intent.action.VIEW\"\n"
    "    invoke-direct {v0, v1}, Landroid/content/Intent;-><init>(Ljava/lang/String;)V\n"
    "    const-string v1, \"https://github.com/xo6000/SnapDragon-Releases/releases/latest/download/snapdragon_signed.apk\"\n"
    "    invoke-static {v1}, Landroid/net/Uri;->parse(Ljava/lang/String;)Landroid/net/Uri;\n"
    "    move-result-object v1\n"
    "    invoke-virtual {v0, v1}, Landroid/content/Intent;->setData(Landroid/net/Uri;)Landroid/content/Intent;\n"
    "    invoke-virtual {p0, v0}, Landroid/app/Activity;->startActivity(Landroid/content/Intent;)V\n"
    "    sget-object v0, Lo/kib;->a:Lo/kib;\n"
    "    return-object v0\n"
    ".end method"
)
src, count = re.subn(sig, replacement, src)
if count != 1:
    raise SystemExit(f"Expected one About update callback, found {count}; refusing to build")
about.write_text(src, encoding="utf-8")

# Apktool stores the decoded package version in apktool.yml, not AndroidManifest.xml.
# Update only the known source version; accept the target version for repeatable builds.
meta = root / "apktool.yml"
if not meta.exists():
    raise SystemExit("apktool.yml not found; refusing to build")
ys = meta.read_text(encoding="utf-8")
matches = list(re.finditer(r"(?m)^(\s*versionCode:\s*)(['\"]?)(\d+)(['\"]?)\s*$", ys))
if len(matches) != 1:
    candidates = [line.strip() for line in ys.splitlines() if "versionCode" in line]
    raise SystemExit(f"Expected one numeric versionCode in apktool.yml; found {len(matches)}. Candidates: {candidates!r}")
match = matches[0]
current = int(match.group(3))
if current in (76571501, 76571502):
    ys = ys[:match.start(3)] + "76571503" + ys[match.end(3):]
elif current != 76571503:
    raise SystemExit(f"Unexpected source versionCode {current}; refusing to publish under v76571503")
meta.write_text(ys, encoding="utf-8")
print(f"About > Update opens the latest public SnapDragon APK; versionCode is 76571503.")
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

apktool b "$WORK_DIR" -o "$OUT_APK"
echo "Built $OUT_APK"
,
    "    # Refresh update row after Z0() has initialized its loading state.\n"
    "    invoke-virtual {p0}, Lcom/snaptube/premium/user/activity/MeAboutActivity;->m1()V\n"
    "    return-void",
    method,
    count=1
)
src = src[:m.start()] + method + src[m.end():]
p.write_text(src, encoding="utf-8")
print("About update row refresh placed after Z0() and onCreate initialization.")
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

# Remove the stock self-upgrade entry points without touching download/install flows.
python3 - "$WORK_DIR" <<'PY'
import pathlib, re, sys
root = pathlib.Path(sys.argv[1])
manifest = root / "AndroidManifest.xml"
s = manifest.read_text(encoding="utf-8")
s, _ = re.subn(
    r'<receiver\b(?=[^>]*android:name="com\.snaptube\.premium\.selfupgrade\.CheckSelfUpgradeReceiver")[\s\S]*?</receiver>',
    '', s, flags=re.I)
for name in (
    "com.snaptube.premium.selfupgrade.force.ForceUpdateActivity",
    "com.snaptube.premium.selfupgrade.normal.NormalUpdateActivity",
    "com.snaptube.premium.selfupgrade.InstallNewPackageActivity",
):
    s, _ = re.subn(r'<activity\b(?=[^>]*android:name="' + re.escape(name) + r'")[^>]*/>', '', s)
if "com.snaptube.premium.selfupgrade." in s:
    raise SystemExit("Self-upgrade manifest component remains; refusing to build")
manifest.write_text(s, encoding="utf-8")

# Route the existing About > Update callback to the public SnapDragon APK.
about = root / "smali_classes4/com/snaptube/premium/user/activity/MeAboutActivity.smali"
if not about.exists():
    raise SystemExit("MeAboutActivity Smali not found; refusing to build")
src = about.read_text(encoding="utf-8")
sig = r'(?ms)^\.method public static final n1\(Lcom/snaptube/premium/user/activity/MeAboutActivity;Landroid/view/View;\)Lo/kib;\n.*?^\.end method'
replacement = (
    ".method public static final n1(Lcom/snaptube/premium/user/activity/MeAboutActivity;Landroid/view/View;)Lo/kib;\n"
    "    .locals 2\n"
    "    new-instance v0, Landroid/content/Intent;\n"
    "    const-string v1, \"android.intent.action.VIEW\"\n"
    "    invoke-direct {v0, v1}, Landroid/content/Intent;-><init>(Ljava/lang/String;)V\n"
    "    const-string v1, \"https://github.com/xo6000/SnapDragon-Releases/releases/latest/download/snapdragon_signed.apk\"\n"
    "    invoke-static {v1}, Landroid/net/Uri;->parse(Ljava/lang/String;)Landroid/net/Uri;\n"
    "    move-result-object v1\n"
    "    invoke-virtual {v0, v1}, Landroid/content/Intent;->setData(Landroid/net/Uri;)Landroid/content/Intent;\n"
    "    invoke-virtual {p0, v0}, Landroid/app/Activity;->startActivity(Landroid/content/Intent;)V\n"
    "    sget-object v0, Lo/kib;->a:Lo/kib;\n"
    "    return-object v0\n"
    ".end method"
)
src, count = re.subn(sig, replacement, src)
if count != 1:
    raise SystemExit(f"Expected one About update callback, found {count}; refusing to build")
about.write_text(src, encoding="utf-8")

# Apktool stores the decoded package version in apktool.yml, not AndroidManifest.xml.
# Update only the known source version; accept the target version for repeatable builds.
meta = root / "apktool.yml"
if not meta.exists():
    raise SystemExit("apktool.yml not found; refusing to build")
ys = meta.read_text(encoding="utf-8")
matches = list(re.finditer(r"(?m)^(\s*versionCode:\s*)(['\"]?)(\d+)(['\"]?)\s*$", ys))
if len(matches) != 1:
    candidates = [line.strip() for line in ys.splitlines() if "versionCode" in line]
    raise SystemExit(f"Expected one numeric versionCode in apktool.yml; found {len(matches)}. Candidates: {candidates!r}")
match = matches[0]
current = int(match.group(3))
if current in (76571501, 76571502):
    ys = ys[:match.start(3)] + "76571503" + ys[match.end(3):]
elif current != 76571503:
    raise SystemExit(f"Unexpected source versionCode {current}; refusing to publish under v76571503")
meta.write_text(ys, encoding="utf-8")
print(f"About > Update opens the latest public SnapDragon APK; versionCode is 76571503.")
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

apktool b "$WORK_DIR" -o "$OUT_APK"
echo "Built $OUT_APK"
