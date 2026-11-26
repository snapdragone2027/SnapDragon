#!/usr/bin/env bash
set -euo pipefail

APK="${INPUT_APK:-base.apk}"
WORK="${DEX_WORK_DIR:-reference2-dex-editable}"
OUT="${DEX_OUTPUT_DIR:-reference2-dex-artifacts}"

command -v apktool >/dev/null || { echo "apktool is required" >&2; exit 1; }
command -v python3 >/dev/null || { echo "python3 is required" >&2; exit 1; }
test -f "$APK" || { echo "Missing input APK: $APK" >&2; exit 1; }

rm -rf "$WORK" "$OUT"
mkdir -p "$OUT/original" "$OUT/editable"

original_sha="$(sha256sum "$APK" | awk '{print $1}')"
cp --preserve=mode,timestamps "$APK" "$OUT/original/base.apk"

python3 - "$APK" "$OUT/original/dex" "$OUT/original-dex-manifest.tsv" <<'PY'
import hashlib, pathlib, re, sys, zipfile
apk, dest, listing = sys.argv[1:]
dest = pathlib.Path(dest)
dest.mkdir(parents=True, exist_ok=True)
with zipfile.ZipFile(apk) as z:
    names = sorted(n for n in z.namelist()
                   if n.count("/") == 0 and re.fullmatch(r"classes(?:[0-9]+)?\.dex", n))
    if not names:
        raise SystemExit("No root classes*.dex entries found in input APK")
    with open(listing, "w", encoding="utf-8") as out:
        for name in names:
            data = z.read(name)
            (dest / name).write_bytes(data)
            out.write(f"{name}\t{len(data)}\t{hashlib.sha256(data).hexdigest()}\n")
PY

# Decode every APK component: manifest, resources, assets, native libraries,
# unknown files, and every classes*.dex into editable Smali trees.
apktool d -f "$APK" -o "$WORK"

mapfile -t smali_dirs < <(find "$WORK" -maxdepth 1 -type d -name 'smali*' | sort)
if [[ "${#smali_dirs[@]}" -eq 0 ]]; then
  echo "APK decode produced no editable smali directories" >&2
  exit 1
fi
cp -a "$WORK/." "$OUT/editable/"

python3 - "$WORK" "$OUT" <<'PY'
import hashlib, pathlib, sys
root, out = map(pathlib.Path, sys.argv[1:])
files = sorted(p for p in root.rglob("*") if p.is_file())
smali_files = [p for p in files if p.suffix == ".smali"]
if not smali_files:
    raise SystemExit("No editable Smali files were generated")
with (out / "decoded-file-manifest.tsv").open("w", encoding="utf-8") as f:
    for p in files:
        rel = p.relative_to(root).as_posix()
        data = p.read_bytes()
        f.write(f"{rel}\t{len(data)}\t{hashlib.sha256(data).hexdigest()}\n")
(out / "decoded-summary.txt").write_text(
    f"Decoded files: {len(files)}\nSmali files: {len(smali_files)}\n",
    encoding="utf-8")
PY

original_count="$(wc -l < "$OUT/original-dex-manifest.tsv" | tr -d ' ')"
smali_count="$(find "$OUT/editable" -type f -name '*.smali' | wc -l | tr -d ' ')"
test "$original_count" -eq "${#smali_dirs[@]}"

# Attempt a real round-trip rebuild from the decoded workspace. Keep the
# editable source artifact even if apktool cannot rebuild a vendor-specific
# resource construct; record the exact diagnostic rather than masking it.
rebuild_status="failed"
rebuild_log="$OUT/rebuild.log"
if apktool b "$WORK" -o "$OUT/rebuilt-unsigned.apk" >"$rebuild_log" 2>&1; then
  if unzip -t "$OUT/rebuilt-unsigned.apk" >>"$rebuild_log" 2>&1; then
    rebuild_status="success"
  else
    rm -f "$OUT/rebuilt-unsigned.apk"
    echo "APK ZIP integrity check failed." >>"$rebuild_log"
  fi
fi

cat > "$OUT/WORKSPACE-STATUS.txt" <<EOF
SnapDragon full editable APK workspace
Input APK SHA-256: $original_sha
Original DEX entries: $original_count
Editable Smali files: $smali_count
apktool version: $(apktool --version)
Original immutable APK: original/base.apk
Original immutable DEX: original/dex/
Full editable decoded APK tree: editable/
Decoded file inventory: decoded-file-manifest.tsv

The complete decoded tree includes manifest, resources, assets, native libraries,
unknown files and all Smali directories. Original APK and DEX files are preserved.
This is a decoded editable source workspace, not a byte-identical rebuilt APK.
No app behavior, service endpoint, branding, or DEX instruction has been changed.
Round-trip rebuild status: $rebuild_status
Rebuild diagnostic: rebuild.log
If successful, rebuilt unsigned APK: rebuilt-unsigned.apk

EOF

echo "Full editable APK workspace extraction completed."
cat "$OUT/WORKSPACE-STATUS.txt"
