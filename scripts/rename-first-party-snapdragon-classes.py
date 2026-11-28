#!/usr/bin/env python3
"""Rename first-party SnapTube-named classes to SnapDragon without moving files.

Only SnapDragon application namespaces and the app-owned Phoenix logger wrapper
are renamed. Third-party SDK/API classes such as net.pubnative.* are kept.
Smali source paths and filenames intentionally remain unchanged.
"""
from pathlib import Path
import re
import sys

root = Path(sys.argv[1])
owned_prefixes = (
    # Customer app namespaces after the com.snaptube -> com.snapdragon migration.
    "Lcom/snapdragon/",
    # First-party branded logger wrapper used by the app download service.
    "Lcom/phoenix/slog/",
)
text_suffixes = {
    ".smali", ".xml", ".json", ".txt", ".properties", ".yml", ".yaml",
    ".html", ".htm", ".js", ".css", ".kt", ".java", ".cfg", ".ini",
    ".gradle", ".mf", ".plist",
}
brand_token = re.compile(r"snaptube", re.IGNORECASE)
class_pattern = re.compile(r"(?m)^\.class\s+[^\n]*?\s(L[^;]+;)")

mapping = {}
for tree in sorted(root.glob("smali*")):
    if not tree.is_dir():
        continue
    for path in tree.rglob("*.smali"):
        source = path.read_text(encoding="utf-8")
        match = class_pattern.search(source)
        if not match:
            continue
        old = match.group(1)
        if not old.startswith(owned_prefixes) or not brand_token.search(old):
            continue
        new = brand_token.sub("SnapDragon", old)
        if new == old:
            continue
        mapping[old] = new

if not mapping:
    raise SystemExit("No first-party SnapTube-named classes found; refusing a silent no-op")

declared = set()
for tree in sorted(root.glob("smali*")):
    if tree.is_dir():
        for path in tree.rglob("*.smali"):
            match = class_pattern.search(path.read_text(encoding="utf-8"))
            if match:
                declared.add(match.group(1))

collisions = sorted(new for old, new in mapping.items() if new in declared and new not in mapping)
if collisions:
    raise SystemExit("Refusing class rename collision: " + ", ".join(collisions[:20]))

# Update complete descriptors and fully-qualified source names everywhere,
# including references in manifests/resources. Do not touch SDK-owned namespaces.
replacements = []
for old, new in mapping.items():
    old_path, new_path = old[1:-1], new[1:-1]
    replacements.append((old, new))
    replacements.append((old_path, new_path))
    replacements.append((old_path.replace("/", "."), new_path.replace("/", ".")))
    # This provider is declared in a customer-owned authority namespace that
    # intentionally differs from its implementation package.
    if old_path.endswith("/SnaptubeContentProvider"):
        replacements.append((
            "com.snapdragon.customer.provider.SnaptubeContentProvider",
            "com.snapdragon.customer.provider.SnapDragonContentProvider",
        ))

changed_files = 0
for path in root.rglob("*"):
    if not path.is_file() or path.suffix.lower() not in text_suffixes:
        continue
    try:
        source = path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        continue
    updated = source
    for before, after in replacements:
        updated = updated.replace(before, after)
    # Keep source metadata aligned while retaining the actual file path/name.
    if path.suffix.lower() == ".smali":
        for old, new in mapping.items():
            old_simple = old.rsplit("/", 1)[-1][:-1]
            new_simple = new.rsplit("/", 1)[-1][:-1]
            updated = re.sub(
                r'(?m)^(\.source\s+")' + re.escape(old_simple) + r'(")$',
                lambda m: m.group(1) + new_simple + m.group(2),
                updated,
            )
    if updated != source:
        path.write_text(updated, encoding="utf-8")
        changed_files += 1

# Verify every rewritten class declaration and reference is clean.
remaining = []
remaining_refs = []
for tree in sorted(root.glob("smali*")):
    if not tree.is_dir():
        continue
    for path in tree.rglob("*.smali"):
        source = path.read_text(encoding="utf-8")
        match = class_pattern.search(source)
        if match and match.group(1).startswith(owned_prefixes) and brand_token.search(match.group(1)):
            remaining.append(f"{path}: {match.group(1)}")
if remaining:
    raise SystemExit("First-party legacy class descriptors remain:\n" + "\n".join(remaining[:30]))

for path in root.rglob("*"):
    if not path.is_file() or path.suffix.lower() not in text_suffixes:
        continue
    try:
        data = path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        continue
    for old, new in replacements:
        if old in data:
            remaining_refs.append(f"{path}: {old}")
            break
if remaining_refs:
    raise SystemExit("First-party legacy class references remain:\n" + "\n".join(remaining_refs[:30]))

print(
    f"First-party class branding pass: renamed {len(mapping)} class descriptors "
    f"across {changed_files} text files; all Smali paths and filenames preserved."
)
