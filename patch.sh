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

# Internal update UI patch intentionally omitted: customer build has no external update entry point.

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
s, receiver_count = re.subn(
    r'<receiver\\b(?=[^>]*android:name="com\\.snaptube\\.premium\\.selfupgrade\\.CheckSelfUpgradeReceiver")[\\s\\S]*?</receiver>',
    '', s, flags=re.I)
for name in (
    "com.snaptube.premium.selfupgrade.force.ForceUpdateActivity",
    "com.snaptube.premium.selfupgrade.normal.NormalUpdateActivity",
    "com.snaptube.premium.selfupgrade.InstallNewPackageActivity",
):
    s, _ = re.subn(r'<activity\\b(?=[^>]*android:name="' + re.escape(name) + r'")[^>]*/>', '', s)
if "com.snaptube.premium.selfupgrade." in s:
    raise SystemExit("Self-upgrade manifest component remains; refusing to build")
manifest.write_text(s, encoding="utf-8")

# The About-screen update callback becomes a safe no-op; it must not launch a web URL or updater.
about = root / "smali_classes4/com/snaptube/premium/user/activity/MeAboutActivity.smali"
if about.exists():
    src = about.read_text(encoding="utf-8")
    sig = r'(?ms)^\\.method public static final n1\\(Lcom/snaptube/premium/user/activity/MeAboutActivity;Landroid/view/View;\\)Lo/kib;\\n.*?^\\.end method'
    replacement = (
        ".method public static final n1(Lcom/snaptube/premium/user/activity/MeAboutActivity;Landroid/view/View;)Lo/kib;\\n"
        "    .locals 0\\n"
        "    sget-object v0, Lo/kib;->a:Lo/kib;\\n"
        "    return-object v0\\n"
        ".end method"
    )
    src, count = re.subn(sig, replacement, src)
    if count != 1:
        raise SystemExit(f"Expected one About update callback, found {count}; refusing to build")
    about.write_text(src, encoding="utf-8")
else:
    raise SystemExit("MeAboutActivity Smali not found; refusing to build")
print("Removed self-upgrade manifest components and disabled About update action.")
PY

apktool b "$WORK_DIR" -o "$OUT_APK"
echo "Built $OUT_APK"
