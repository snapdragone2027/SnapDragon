#!/usr/bin/env python3
"""Rename remaining bundled com.snaptube namespaces to com.snapdragon in place.

Class descriptors and all textual references are updated. Physical Smali source
paths, filenames, method bodies, and class suffixes are preserved. A complete
old->new class map is emitted for review.
"""
from pathlib import Path
import re
import sys

root = Path(sys.argv[1])
report = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("reports/namespace-rename-map.txt")
text_suffixes = {
    ".smali", ".xml", ".json", ".txt", ".properties", ".yml", ".yaml",
    ".html", ".htm", ".js", ".css", ".kt", ".java", ".cfg", ".ini",
    ".gradle", ".mf", ".plist", ".toml", ".webmanifest",
}
decl_re = re.compile(r"(?m)^(\.class\s+[^\n]*?\s)(Lcom/snaptube/[^;]+;)")
mapping = {}
declared = set()

# Preserve known third-party mediation hooks and one opaque obfuscated class:
# these legacy identifiers are compatibility data, not owned namespace declarations.
protected_suffixes = (
    "net/pubnative/mediation/monitor/JumpIntentClassifier.smali",
    "net/pubnative/mediation/monitor/BannerAutoRedirectMonitor.smali",
    "o/td5.smali",
)

def is_protected(path):
    rel = path.relative_to(root).as_posix()
    return any(rel.endswith(suffix) for suffix in protected_suffixes)

for tree in sorted(root.glob("smali*")):
    if not tree.is_dir():
        continue
    for path in tree.rglob("*.smali"):
        if is_protected(path):
            continue
        source = path.read_text(encoding="utf-8")
        for match in decl_re.finditer(source):
            old = match.group(2)
            new = old.replace("Lcom/snaptube/", "Lcom/snapdragon/", 1)
            mapping[old] = new
        for match in re.finditer(r"(?m)^\.class\s+[^\n]*?\s(L[^;]+;)", source):
            declared.add(match.group(1))

if not mapping:
    print("No remaining com.snaptube class declarations found; reference-only pass will still run.")

targets = list(mapping.values())
if len(targets) != len(set(targets)):
    raise SystemExit("Refusing duplicate destination class descriptors.")
collisions = sorted(new for old, new in mapping.items() if new in declared and new not in mapping)
if collisions:
    raise SystemExit("Refusing class descriptor collisions: " + ", ".join(collisions[:25]))

replacements = [
    ("Lcom/snaptube/", "Lcom/snapdragon/"),
    ("com/snaptube/", "com/snapdragon/"),
    ("com.snaptube.", "com.snapdragon."),
    ("snaptube.intent.action.", "snapdragon.intent.action."),
    ("snaptube://", "snapdragon://"),
]
changed_files = 0
for path in root.rglob("*"):
    if not path.is_file() or path.suffix.lower() not in text_suffixes or is_protected(path):
        continue
    try:
        before = path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        continue
    after = before
    for old, new in replacements:
        after = after.replace(old, new)
    if after != before:
        path.write_text(after, encoding="utf-8")
        changed_files += 1

# Confirm all declarations and text references migrated. File paths are not moved.
remaining = []
for path in root.rglob("*"):
    if not path.is_file() or path.suffix.lower() not in text_suffixes or is_protected(path):
        continue
    try:
        data = path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        continue
    if "com.snaptube" in data or "com/snaptube/" in data or "snaptube.intent.action." in data or "snaptube://" in data:
        remaining.append(str(path.relative_to(root)))
if remaining:
    raise SystemExit("Legacy internal namespace/scheme remains in: " + ", ".join(remaining[:40]))

report.parent.mkdir(parents=True, exist_ok=True)
rows = [
    "SnapDragon namespace migration map",
    "Physical Smali paths and filenames preserved; only class descriptors/references changed.",
    f"Class descriptors renamed: {len(mapping)}",
    f"Text files updated: {changed_files}",
    "",
    "OLD -> NEW",
]
rows.extend(f"{old} -> {new}" for old, new in sorted(mapping.items()))
rows.extend([
    "",
    "Namespace rules:",
    "com.snaptube.* -> com.snapdragon.*",
    "com/snaptube/* -> com/snapdragon/*",
    "snaptube.intent.action.* -> snapdragon.intent.action.*",
    "snaptube:// -> snapdragon://",
    "",
    "Not changed: physical source paths/filenames, method bodies, third-party SDKs outside com.snaptube, and external service hostnames.",
    "Protected legacy integration/opaque files (not rewritten):",
    *[f"  {suffix}" for suffix in protected_suffixes],
])
report.write_text("\n".join(rows) + "\n", encoding="utf-8")
print(f"Namespace migration passed: {len(mapping)} class descriptors; {changed_files} text files.")
print(f"Old-to-new mapping written to {report}.")
