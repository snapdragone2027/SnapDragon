#!/usr/bin/env python3
"""Relocate all app-owned com.snaptube namespaces while preserving external URLs."""
import pathlib
import re
import shutil
import sys

root = pathlib.Path(sys.argv[1])
old_dot = "com.snaptube"
new_dot = "com.snapdragon.client"
old_slash = "com/snaptube"
new_slash = "com/snapdragon/client"
url_re = re.compile(r"https?://[^\\s\"'<>]+", re.IGNORECASE)

def rewrite_text(data):
    # Preserve complete HTTP(S) URLs, including any legacy-looking text in them.
    pieces = []
    cursor = 0
    for match in url_re.finditer(data):
        before = data[cursor:match.start()]
        before = before.replace(old_dot, new_dot).replace(old_slash, new_slash)
        pieces.append(before)
        pieces.append(match.group(0))
        cursor = match.end()
    tail = data[cursor:].replace(old_dot, new_dot).replace(old_slash, new_slash)
    pieces.append(tail)
    return "".join(pieces)

changed_files = 0
for path in sorted(root.rglob("*")):
    if not path.is_file():
        continue
    try:
        data = path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        continue
    updated = rewrite_text(data)
    if updated != data:
        path.write_text(updated, encoding="utf-8")
        changed_files += 1

# Merge every remaining com/snaptube package into com/snapdragon/client.
# The premium subtree may already have been relocated by an earlier build
# script revision, so merge rather than assuming the destination is absent.
def merge_tree(source, destination):
    destination.mkdir(parents=True, exist_ok=True)
    for child in list(source.iterdir()):
        target = destination / child.name
        if child.is_dir():
            merge_tree(child, target)
            child.rmdir()
        else:
            if target.exists():
                if target.is_file() and child.is_file() and target.read_bytes() == child.read_bytes():
                    child.unlink()
                else:
                    raise SystemExit(f"Namespace relocation collision: {child} -> {target}")
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(child), str(target))
    source.rmdir()

for old_root in sorted(root.rglob("com/snaptube"), key=lambda p: len(p.parts), reverse=True):
    if old_root.is_dir():
        new_root = old_root.parent / "snapdragon" / "client"
        merge_tree(old_root, new_root)

# Fail closed on leftover package references, but ignore HTTP(S) URLs.
leftovers = []
for path in root.rglob("*"):
    if not path.is_file():
        continue
    try:
        data = path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        continue
    scrubbed = url_re.sub("", data)
    if old_dot in scrubbed or old_slash in scrubbed:
        leftovers.append(str(path.relative_to(root)))
if leftovers:
    raise SystemExit("Old internal namespace remains in: " + ", ".join(leftovers[:30]))

print(f"Relocated app-owned namespace {old_dot} -> {new_dot}; updated {changed_files} decoded text files.")
print("Preserved HTTP(S) URLs and all suffixes such as downloader, player, ads, and multiselect.")
