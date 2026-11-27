#!/usr/bin/env python3
"""Relocate the app-owned Snaptube Premium Java namespace in decoded APK text."""
import pathlib, sys

root = pathlib.Path(sys.argv[1])
old_dot = "com.snaptube.premium"
new_dot = "com.snapdragon.client"
old_slash = "com/snaptube/premium"
new_slash = "com/snapdragon/client"

changed_files = 0
for path in sorted(root.rglob("*")):
    if not path.is_file():
        continue
    try:
        data = path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        continue
    updated = data.replace(old_dot, new_dot).replace(old_slash, new_slash)
    if updated != data:
        path.write_text(updated, encoding="utf-8")
        changed_files += 1

# Move Smali/resource directory trees to match the rewritten class descriptors.
for old_dir in sorted(root.rglob("com/snaptube/premium"), key=lambda p: len(p.parts), reverse=True):
    if not old_dir.is_dir():
        continue
    new_dir = old_dir.parent.parent / "snapdragon" / "client"
    new_dir.parent.mkdir(parents=True, exist_ok=True)
    if new_dir.exists():
        raise SystemExit(f"Namespace destination already exists: {new_dir}")
    old_dir.rename(new_dir)

# Fail closed if any old Java namespace survived in decoded text files.
leftovers = []
for path in root.rglob("*"):
    if not path.is_file():
        continue
    try:
        data = path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        continue
    if old_dot in data or old_slash in data:
        leftovers.append(str(path.relative_to(root)))
if leftovers:
    raise SystemExit("Old internal namespace remains in: " + ", ".join(leftovers[:20]))

print(f"Relocated app-owned namespace {old_dot} -> {new_dot}; updated {changed_files} decoded text files.")
print("External service URLs and unrelated SDK namespaces were not rewritten.")
