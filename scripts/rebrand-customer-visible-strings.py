#!/usr/bin/env python3
"""Replace only customer-visible legacy brand words inside Android string resources.

Does not alter resource keys, file names, package/class names, URLs, Firebase
identifiers, deep links, analytics tokens, or slash-delimited internal paths.
"""
from pathlib import Path
import re
import sys

root = Path(sys.argv[1])
changed_files = 0
changed_values = 0
patterns = (
    (re.compile(r"(?i)Snap\\s*Dragon"), "SnapDragon"),
    (re.compile(r"(?i)(?<![A-Za-z0-9_./])SnapTube(?![A-Za-z0-9_./])"), "SnapDragon"),
)

for path in sorted(root.glob("res/values*/strings.xml")):
    source = path.read_text(encoding="utf-8")
    file_changes = 0

    def replace_string(match):
        nonlocal_dummy = None
        nonlocal_count = [0]
        value = match.group(2)
        # URL/config/path strings are operational identifiers, not display branding.
        if "://" in value or "/" in value or ".firebaseio." in value or ".appspot.com" in value:
            return match.group(0)
        updated = value
        for pattern, replacement in patterns:
            updated, count = pattern.subn(replacement, updated)
            nonlocal_count[0] += count
        if nonlocal_count[0]:
            nonlocal file_changes
            file_changes += nonlocal_count[0]
        return match.group(1) + updated + match.group(3)

    updated = re.sub(r'(<string\\b[^>]*>)(.*?)(</string>)', replace_string, source, flags=re.S)
    if updated != source:
        path.write_text(updated, encoding="utf-8")
        changed_files += 1
        changed_values += file_changes

print(f"Customer-visible string branding updated: {changed_values} values across {changed_files} localized string files.")
