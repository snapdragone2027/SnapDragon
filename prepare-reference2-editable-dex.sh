#!/usr/bin/env bash
set -euo pipefail

APK="${INPUT_APK:-base.apk}"
WORK="${DEX_WORK_DIR:-reference2-dex-editable}"
OUT="${DEX_OUTPUT_DIR:-reference2-dex-artifacts}"

command -v apktool >/dev/null || { echo "apktool is required" >&2; exit 1; }
command -v python3 >/dev/null || { echo "python3 is required" >&2; exit 1; }
test -f "$APK" || { echo "Missing input APK: $APK" >&2; exit 1; }

rm -rf "$WORK" "$OUT"
mkdir -p "$OUT/original-dex" "$OUT/editable-smali"

original_sha="$(sha256sum "$APK" | awk '{print $1}')"
python3 - "$APK" "$OUT/original-dex" "$OUT/original-dex-list.txt" <<'PY'
import hashlib, pathlib, sys, zipfile
apk, dest, listing = sys.argv[1:]
dest = pathlib.Path(dest)
with zipfile.ZipFile(apk) as z:
    names = sorted(n for n in z.namelist()
                   if n.count("/") == 0 and
                   __import__("re").fullmatch(r"classes(?:[0-9]+)?\.dex", n))
    if not names:
        raise SystemExit("No root classes*.dex entries found in input APK")
    with open(listing, "w", encoding="utf-8") as out:
        for name in names:
            data = z.read(name)
            (dest / name).write_bytes(data)
            out.write(f"{name}\t{len(data)} bytes\t{hashlib.sha256(data).hexdigest()}\n")
PY

apktool d -f "$APK" -o "$WORK"
mapfile -t smali_dirs < <(find "$WORK" -maxdepth 1 -type d -name 'smali*' | sort)
if [[ "${#smali_dirs[@]}" -eq 0 ]]; then
  echo "APK decode produced no editable smali directories" >&2
  exit 1
fi
for dir in "${smali_dirs[@]}"; do
  cp -a "$dir" "$OUT/editable-smali/"
done

apktool b "$WORK" -o "$OUT/snapdragon-editable-workspace-unsigned.apk"
test -s "$OUT/snapdragon-editable-workspace-unsigned.apk"

python3 - "$OUT/snapdragon-editable-workspace-unsigned.apk" "$OUT/rebuilt-dex-list.txt" <<'PY'
import pathlib, re, sys, zipfile
apk, listing = sys.argv[1:]
with zipfile.ZipFile(apk) as z:
    names = sorted(n for n in z.namelist()
                   if n.count("/") == 0 and re.fullmatch(r"classes(?:[0-9]+)?\.dex", n))
    if not names:
        raise SystemExit("Rebuilt APK contains no root classes*.dex entries")
    pathlib.Path(listing).write_text("\n".join(names) + "\n", encoding="utf-8")
PY

original_count="$(wc -l < "$OUT/original-dex-list.txt" | tr -d ' ')"
rebuilt_count="$(wc -l < "$OUT/rebuilt-dex-list.txt" | tr -d ' ')"
if [[ "$original_count" != "$rebuilt_count" ]]; then
  echo "DEX entry count changed: original=$original_count rebuilt=$rebuilt_count" >&2
  exit 1
fi

cat > "$OUT/WORKSPACE-STATUS.txt" <<EOF
SnapDragon editable DEX workspace
Input APK SHA-256: $original_sha
Original DEX entries: $original_count
Rebuilt DEX entries: $rebuilt_count
apktool version: $(apktool --version)
Editable source: editable-smali/
Immutable comparison baseline: original-dex/
Unsigned rebuilt test APK: snapdragon-editable-workspace-unsigned.apk

IMPORTANT:
- The original APK and original DEX files are not modified.
- Smali is an editable representation; rebuilt DEX bytes are not expected to be identical.
- This is a decode/rebuild baseline only. No SnapDragon endpoints, branding, or app behavior have been changed yet.
- Do not publish this unsigned test APK.
EOF

echo "Editable DEX workspace created and rebuilt successfully."
cat "$OUT/WORKSPACE-STATUS.txt"
