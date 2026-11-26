#!/usr/bin/env bash
set -euo pipefail

ORIGINAL_APK="${1:-base.apk}"
BUILT_APK="${2:-unsigned_snapdragon.apk}"
command -v aapt >/dev/null || { echo "aapt is required for APK verification" >&2; exit 1; }
command -v python3 >/dev/null || { echo "python3 is required for APK verification" >&2; exit 1; }
test -s "$ORIGINAL_APK" || { echo "Missing original APK: $ORIGINAL_APK" >&2; exit 1; }
test -s "$BUILT_APK" || { echo "Missing rebuilt APK: $BUILT_APK" >&2; exit 1; }

python3 - "$ORIGINAL_APK" "$BUILT_APK" <<'PY'
import hashlib
import re
import subprocess
import sys
import zipfile

original, rebuilt = sys.argv[1:3]

def dex_hashes(path):
    with zipfile.ZipFile(path) as z:
        names = sorted(n for n in z.namelist()
                       if re.fullmatch(r"classes(?:[0-9]+)?\.dex", n))
        if not names:
            raise SystemExit(f"FAIL: no DEX files found in {path}")
        return {n: hashlib.sha256(z.read(n)).hexdigest() for n in names}

def package_identity(path):
    out = subprocess.check_output(["aapt", "dump", "badging", path], text=True)
    line = next((x for x in out.splitlines() if x.startswith("package:")), "")
    m = re.search(r"name='([^']+)'\s+versionCode='([^']+)'\s+versionName='([^']*)'", line)
    if not m:
        raise SystemExit(f"FAIL: cannot read package/version identity from {path}")
    return m.groups()

def permissions(path):
    out = subprocess.check_output(["aapt", "dump", "permissions", path], text=True)
    return sorted(x.strip() for x in out.splitlines()
                  if x.strip().startswith("uses-permission:"))

before_dex, after_dex = dex_hashes(original), dex_hashes(rebuilt)
if before_dex != after_dex:
    missing = sorted(set(before_dex) - set(after_dex))
    added = sorted(set(after_dex) - set(before_dex))
    changed = sorted(k for k in set(before_dex) & set(after_dex)
                     if before_dex[k] != after_dex[k])
    raise SystemExit(f"FAIL: DEX changed; missing={missing}, added={added}, changed={changed}")
if package_identity(original) != package_identity(rebuilt):
    raise SystemExit("FAIL: package name/version changed during branding patch")
if permissions(original) != permissions(rebuilt):
    raise SystemExit("FAIL: Android permissions changed during branding patch")

print("PASS: all original DEX files are byte-identical")
print("PASS: package name, versionCode and versionName are unchanged")
print("PASS: Android permission declarations are unchanged")
print("Protected application code was not modified by this branding-only patch.")
print("NOTE: this validates preservation only; it does not validate or activate an ad SDK.")
PY
