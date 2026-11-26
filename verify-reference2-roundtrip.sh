#!/usr/bin/env bash
set -euo pipefail

ORIGINAL="${ORIGINAL_APK:-reference2-dex-artifacts/original/base.apk}"
REBUILT="${REBUILT_APK:-reference2-dex-artifacts/rebuilt-unsigned.apk}"
DECODED="${ROUNDTRIP_DECODE_DIR:-reference2-roundtrip-check}"

test -s "$ORIGINAL" || { echo "Missing preserved original APK: $ORIGINAL" >&2; exit 1; }
test -s "$REBUILT" || { echo "Missing rebuilt APK: $REBUILT" >&2; exit 1; }
command -v apktool >/dev/null
command -v unzip >/dev/null
command -v python3 >/dev/null

unzip -t "$ORIGINAL"
unzip -t "$REBUILT"
rm -rf "$DECODED"
apktool d -f "$ORIGINAL" -o "$DECODED/original" >/dev/null
apktool d -f "$REBUILT" -o "$DECODED/rebuilt" >/dev/null

python3 - "$ORIGINAL" "$REBUILT" "$DECODED/original/AndroidManifest.xml" "$DECODED/rebuilt/AndroidManifest.xml" <<'PY'
import sys, zipfile, re, xml.etree.ElementTree as ET
orig_apk, rebuilt_apk, orig_manifest, rebuilt_manifest = sys.argv[1:]

def dex_entries(path):
    with zipfile.ZipFile(path) as z:
        return sorted(n for n in z.namelist()
                      if "/" not in n and re.fullmatch(r"classes(?:[0-9]+)?\\.dex", n))

def manifest(path):
    root = ET.parse(path).getroot()
    ns = "{http://schemas.android.com/apk/res/android}"
    permissions = sorted(
        (e.tag, e.attrib.get(ns + "name", ""))
        for e in root
        if e.tag in ("uses-permission", "uses-permission-sdk-23",
                     "uses-permission-sdk-m", "permission")
    )
    uses = root.find("uses-sdk")
    sdk = {} if uses is None else {
        k: uses.attrib.get(ns + k, "")
        for k in ("minSdkVersion", "targetSdkVersion", "maxSdkVersion")
    }
    return {
        "package": root.attrib.get("package", ""),
        "versionCode": root.attrib.get(ns + "versionCode", ""),
        "versionName": root.attrib.get(ns + "versionName", ""),
        "sdk": sdk,
        "permissions": permissions,
    }

a, b = manifest(orig_manifest), manifest(rebuilt_manifest)
for key in ("package", "versionCode", "versionName", "sdk", "permissions"):
    if a[key] != b[key]:
        raise SystemExit(f"FAIL: manifest {key} differs: original={a[key]!r} rebuilt={b[key]!r}")
da, db = dex_entries(orig_apk), dex_entries(rebuilt_apk)
if not da or da != db:
    raise SystemExit(f"FAIL: DEX entry names/count differ: original={da} rebuilt={db}")
print("PASS: package, version, SDK declarations, and permissions match.")
print(f"PASS: DEX entry names/count match ({len(da)} entries).")
print("PASS: both APK ZIP containers pass integrity checks.")
print("NOTE: DEX byte-for-byte equality and runtime behavior are not asserted by this check.")
print("NOTE: APK signing and on-device installation/launch require separate verification.")
PY
