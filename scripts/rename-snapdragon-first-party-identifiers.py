#!/usr/bin/env python3
"""Apply the requested SnapTube -> SnapDragon migration to decoded APK content.

This intentionally rewrites first-party names, legacy hostnames, and remaining
SnapTube-branded textual identifiers, including SDK-looking names, per the
owner's explicit instruction. External DNS/backend services are not created by
this script; it only changes references embedded in the APK.
"""
from pathlib import Path
import sys

root = Path(sys.argv[1])
if not root.is_dir():
    raise SystemExit(f"Decoded APK directory not found: {root}")

# Specific namespace targets must run before the broad SnapTube token rewrite.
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
    # Exact host migrations requested by the project owner.
    ("api.snaptube.app", "api.snapdragon.app"),
    ("staging.api.snaptube.app", "staging.api.snapdragon.app"),
    ("staging.push.snaptube.app", "staging.push.snapdragon.app"),
    ("callback.ad.snaptube.app", "callback.ad.snapdragon.app"),
    ("static.snaptube.in", "static.snapdragon.app"),
    ("img.snaptube.in", "img.snapdragon.app"),
    ("dl-master.snaptube.app", "dl-master.snapdragon.app"),
    # Remaining branded hostnames are also renamed consistently below.
]

suffixes = {
    ".smali", ".xml", ".json", ".txt", ".properties", ".yml", ".yaml",
    ".html", ".htm", ".js", ".css", ".kt", ".java", ".cfg", ".ini",
    ".gradle", ".mf", ".plist", ".toml", ".md", ".webmanifest",
}
generic_pairs = [
    ("SNAPTUBE", "SNAPDRAGON"),
    ("Snaptube", "SnapDragon"),
    ("snaptube", "snapdragon"),
]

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
    for old, new in generic_pairs:
        after = after.replace(old, new)
    if after != before:
        path.write_text(after, encoding="utf-8")
        changed_files += 1

def merge_move(source: Path, target: Path):
    """Move a path, merging directories and rejecting conflicting file data."""
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        source.rename(target)
        return
    if source.is_dir() and target.is_dir():
        for child in list(source.iterdir()):
            merge_move(child, target / child.name)
        source.rmdir()
        return
    if source.is_file() and target.is_file():
        if source.read_bytes() == target.read_bytes():
            source.unlink()
            return
    raise SystemExit(f"Conflicting namespace/resource path: {source} -> {target}")

# Move the approved Smali package trees into their exact customer namespace.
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
        merge_move(old_dir, target)
        moved += 1

# Rename any remaining decoded resource/file/directory names containing the
# old brand. Deepest paths first so parent directories can be merged safely.
renamed_paths = 0
for path in sorted(root.rglob("*"), key=lambda p: len(p.parts), reverse=True):
    if not path.exists():
        continue
    name = path.name
    new_name = name
    for old, new in generic_pairs:
        new_name = new_name.replace(old, new)
    if new_name != name:
        target = path.with_name(new_name)
        merge_move(path, target)
        renamed_paths += 1

# Final hard check: no SnapTube spelling remains in decoded text or paths.
remaining = []
for path in root.rglob("*"):
    if "snaptube" in str(path).lower():
        remaining.append(f"path: {path}")
    if not path.is_file() or path.suffix.lower() not in suffixes:
        continue
    try:
        data = path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        continue
    if "snaptube" in data.lower():
        remaining.append(f"content: {path}")
if remaining:
    raise SystemExit("Legacy SnapTube references remain:\\n" + "\\n".join(remaining[:50]))

print(
    f"SnapDragon migration complete: {changed_files} text files updated; "
    f"{moved} Smali package directories moved; {renamed_paths} paths renamed."
)
print("All requested host references and remaining textual SnapTube brand spellings were rewritten.")
print("Note: DNS records and compatible backend services must separately exist for the new hosts to work.")
