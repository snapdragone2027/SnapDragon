#!/usr/bin/env python3
"""Set apktool version metadata to the release's numeric version code."""
from pathlib import Path
import re
import sys

if len(sys.argv) != 4:
    raise SystemExit("usage: set-customer-version.py DECODED_DIR VERSION_CODE VERSION_NAME")
root = Path(sys.argv[1])
code = sys.argv[2]
name = sys.argv[3]
if not re.fullmatch(r"[1-9][0-9]{0,8}", code):
    raise SystemExit(f"Invalid Android versionCode: {code!r}")
if not name or any(ch in name for ch in "\r\n"):
    raise SystemExit("Invalid Android versionName")

metadata = root / "apktool.yml"
if not metadata.is_file():
    raise SystemExit("apktool.yml missing; refusing to build with an unknown versionCode")
text = metadata.read_text(encoding="utf-8")
match = re.search(r"(?ms)^versionInfo:\s*\n(?P<body>.*?)(?=^[^ \t#][^\n]*:|\Z)", text)
if not match:
    raise SystemExit("apktool.yml has no versionInfo block")
body = match.group("body")
if not re.search(r"(?m)^  versionCode:\s*.*$", body):
    raise SystemExit("apktool.yml versionInfo.versionCode is missing")
body = re.sub(r"(?m)^  versionCode:\s*.*$", f"  versionCode: '{code}'", body, count=1)
if re.search(r"(?m)^  versionName:\s*.*$", body):
    body = re.sub(r"(?m)^  versionName:\s*.*$", f"  versionName: '{name}'", body, count=1)
else:
    body += f"  versionName: '{name}'\n"
text = text[:match.start("body")] + body + text[match.end("body"):]
metadata.write_text(text, encoding="utf-8")
check = re.search(r"(?ms)^versionInfo:\s*\n(?P<body>.*?)(?=^[^ \t#][^\n]*:|\Z)", text)
if not check or not re.search(rf"(?m)^  versionCode:\s*['\"]?{re.escape(code)}['\"]?\s*$", check.group("body")):
    raise SystemExit("Failed to set versionCode exactly")
print(f"APK metadata set: versionCode={code}, versionName={name}")
