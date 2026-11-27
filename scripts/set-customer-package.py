#!/usr/bin/env python3
"""Set the customer-facing Android application ID while retaining app classes."""
from pathlib import Path
import re, sys

root = Path(sys.argv[1])
manifest = root / "AndroidManifest.xml"
if not manifest.is_file():
    raise SystemExit("AndroidManifest.xml missing")
text = manifest.read_text(encoding="utf-8")

old = "com.snaptube.premium"
new = "com.snapdragon.customer"

# Change only the manifest package attribute; keep implementation class names intact.
text, count = re.subn(r'(<manifest\\b[^>]*?\\bpackage=")' + re.escape(old) + r'(")', r'\\g<1>' + new + r'\\2', text, count=1)
if count != 1:
    raise SystemExit("Expected exactly one manifest package com.snaptube.premium; refusing unsafe rewrite")

# Move app-owned ContentProvider/FileProvider authorities to the new ID.
text, authority_count = re.subn(
    r'(android:authorities=")([^"]*)(")',
    lambda m: m.group(1) + m.group(2).replace(old, new) + m.group(3),
    text
)
if old in re.findall(r'android:authorities="([^"]*)"', text):
    raise SystemExit("Old package remains in provider authorities")

manifest.write_text(text, encoding="utf-8")
if f'package="{new}"' not in text:
    raise SystemExit("Customer package verification failed")
print(f"Application ID changed: {old} -> {new}; implementation classes and download code preserved.")
