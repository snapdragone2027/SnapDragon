#!/usr/bin/env python3
"""Rename the complete app-owned Java/Smali namespace, preserving class/member names."""
from pathlib import Path
import sys

root = Path(sys.argv[1])
old_slash = "com/snaptube/premium"
new_slash = "com/snapdragon/customer"
old_dot = "com.snaptube.premium"
new_dot = "com.snapdragon.customer"

# Rewrite textual references before moving source paths. Binary assets are left untouched.
text_suffixes = {".smali", ".xml", ".json", ".txt", ".properties", ".yml", ".yaml", ".html", ".js", ".kt", ".java", ".cfg", ".ini"}
changed = 0
for path in list(root.rglob("*")):
    if not path.is_file() or path.suffix.lower() not in text_suffixes:
        continue
    try:
        source = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        continue
    updated = source.replace(old_slash, new_slash).replace(old_dot, new_dot)
    if updated != source:
        path.write_text(updated, encoding="utf-8")
        changed += 1

# Move package directories in each multidex Smali tree, retaining all subpackages/classes.
moved = 0
for base in sorted(root.glob("smali*")):
    old_dir = base / "com" / "snaptube" / "premium"
    if old_dir.exists():
        target = base / "com" / "snapdragon" / "customer"
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            raise SystemExit(f"Refusing to merge conflicting package directory: {target}")
        old_dir.rename(target)
        # Remove now-empty legacy parents.
        for parent in (old_dir.parent, old_dir.parent.parent):
            try:
                parent.rmdir()
            except OSError:
                pass
        moved += 1

# Confirm no app-owned namespace references remain in decoded textual sources.
remaining = []
for path in root.rglob("*"):
    if not path.is_file() or path.suffix.lower() not in text_suffixes:
        continue
    try:
        data = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        continue
    if old_slash in data or old_dot in data:
        remaining.append(str(path))
if remaining:
    raise SystemExit("Legacy app namespace references remain: " + ", ".join(remaining[:20]))
if moved == 0:
    raise SystemExit("No legacy app Smali package directories found; refusing partial rename")
print(f"Renamed app namespace in {changed} text files and {moved} Smali trees; class and method names/logic retained.")
