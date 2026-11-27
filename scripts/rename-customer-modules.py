#!/usr/bin/env python3
"""Rename selected bundled SnapTube app modules to SnapDragon and update every textual reference.

Only the explicitly selected first-party module namespaces are rewritten. External SDKs,
service endpoints, URL schemes, analytics tokens and Firebase identifiers are not touched.
"""
from pathlib import Path
import sys

root = Path(sys.argv[1])
pairs = [
    ("com/snaptube/taskManager", "com/snapdragon/taskManager"),
    ("com/snaptube/plugin/extension", "com/snapdragon/plugin/extension"),
    ("com/snaptube/ads", "com/snapdragon/ads"),
    ("com/snaptube/ipc", "com/snapdragon/ipc"),
    ("com.snaptube.taskManager", "com.snapdragon.taskManager"),
    ("com.snaptube.plugin.extension", "com.snapdragon.plugin.extension"),
    ("com.snaptube.ads", "com.snapdragon.ads"),
    ("com.snaptube.ipc", "com.snapdragon.ipc"),
]
suffixes = {
    ".smali", ".xml", ".json", ".txt", ".properties", ".yml", ".yaml",
    ".html", ".htm", ".js", ".css", ".kt", ".java", ".cfg", ".ini",
    ".gradle", ".mf", ".plist"
}

changed_files = 0
for p in list(root.rglob("*")):
    if not p.is_file() or p.suffix.lower() not in suffixes:
        continue
    try:
        old = p.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        continue
    new = old
    for before, after in pairs:
        new = new.replace(before, after)
    if new != old:
        p.write_text(new, encoding="utf-8")
        changed_files += 1

moved = 0
for tree in sorted(root.glob("smali*")):
    for old_rel, new_rel in (
        ("com/snaptube/taskManager", "com/snapdragon/taskManager"),
        ("com/snaptube/plugin/extension", "com/snapdragon/plugin/extension"),
        ("com/snaptube/ads", "com/snapdragon/ads"),
        ("com/snaptube/ipc", "com/snapdragon/ipc"),
    ):
        old_dir = tree / old_rel
        if not old_dir.exists():
            continue
        target = tree / new_rel
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            raise SystemExit(f"Refusing namespace merge collision: {target}")
        old_dir.rename(target)
        moved += 1

remaining = []
for p in root.rglob("*"):
    if not p.is_file() or p.suffix.lower() not in suffixes:
        continue
    try:
        data = p.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        continue
    for before, _ in pairs:
        if before in data:
            remaining.append(f"{p}: {before}")
            break
if remaining:
    raise SystemExit("Selected legacy module refs remain:\n" + "\n".join(remaining[:30]))
print(f"SnapDragon module namespace pass: {changed_files} text files updated; {moved} Smali package directories moved.")
