#!/usr/bin/env python3
"""Rename the explicitly approved first-party SnapTube namespaces and app intents.

Third-party SDK identifiers and production service hosts are deliberately not
rewritten here: SDK names may be contractual, and host migration requires the
SnapDragon DNS records and compatible backend routes to be live first.
"""
from pathlib import Path
import sys

root = Path(sys.argv[1])
pairs = [
    ("com/snaptube/mixed_list", "com/snapdragon/customer/mixed_list"),
    ("com/snaptube/exoplayer", "com/snapdragon/customer/exoplayer"),
    ("com/snaptube/video/videoextractor", "com/snapdragon/customer/video/videoextractor"),
    ("com/snaptube/search", "com/snapdragon/customer/search"),
    ("com/snaptube/musicPlayer", "com/snapdragon/customer/musicPlayer"),
    ("com.snaptube.mixed_list", "com.snapdragon.customer.mixed_list"),
    ("com.snaptube.exoplayer", "com.snapdragon.customer.exoplayer"),
    ("com.snaptube.video.videoextractor", "com.snapdragon.customer.video.videoextractor"),
    ("com.snaptube.search", "com.snapdragon.customer.search"),
    ("com.snaptube.musicPlayer", "com.snapdragon.customer.musicPlayer"),
    ("com.snaptube.MULTI_PKG_ACTION", "com.snapdragon.customer.MULTI_PKG_ACTION"),
    ("com.snaptube.MULTI_PKG_CATEGORY", "com.snapdragon.customer.MULTI_PKG_CATEGORY"),
    ("snaptube.intent.action.", "snapdragon.intent.action."),
    ("snaptube://", "snapdragon://"),
]
suffixes = {
    ".smali", ".xml", ".json", ".txt", ".properties", ".yml", ".yaml",
    ".html", ".htm", ".js", ".css", ".kt", ".java", ".cfg", ".ini",
    ".gradle", ".mf", ".plist"
}

changed_files = 0
for path in list(root.rglob("*")):
    if not path.is_file() or path.suffix.lower() not in suffixes:
        continue
    try:
        before = path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        continue
    after = before
    for old, new in pairs:
        after = after.replace(old, new)
    if after != before:
        path.write_text(after, encoding="utf-8")
        changed_files += 1

moved = 0
for tree in sorted(root.glob("smali*")):
    for old_rel, new_rel in (
        ("com/snaptube/mixed_list", "com/snapdragon/customer/mixed_list"),
        ("com/snaptube/exoplayer", "com/snapdragon/customer/exoplayer"),
        ("com/snaptube/video/videoextractor", "com/snapdragon/customer/video/videoextractor"),
        ("com/snaptube/search", "com/snapdragon/customer/search"),
        ("com/snaptube/musicPlayer", "com/snapdragon/customer/musicPlayer"),
    ):
        old_dir = tree / old_rel
        if not old_dir.exists():
            continue
        target = tree / new_rel
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            raise SystemExit(f"Refusing namespace collision: {target}")
        old_dir.rename(target)
        moved += 1

remaining = []
for path in root.rglob("*"):
    if not path.is_file() or path.suffix.lower() not in suffixes:
        continue
    try:
        data = path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        continue
    for old, _ in pairs:
        if old in data:
            remaining.append(f"{path}: {old}")
            break
if remaining:
    raise SystemExit("Approved legacy app identifiers remain:\\n" + "\\n".join(remaining[:30]))

print(f"SnapDragon first-party rename complete: {changed_files} text files updated; {moved} Smali package directories moved.")
print("Third-party SDK names and legacy service hosts were preserved pending SDK/DNS/backend verification.")
