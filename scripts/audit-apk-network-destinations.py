#!/usr/bin/env python3
"""Inventory network destinations across every decoded APK file without rewriting it.

The report intentionally records hostnames and source paths only; URL query strings,
fragments, credentials, and full signed URLs are never emitted.
"""
from __future__ import annotations
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlsplit
import re
import sys

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else "apk_work")
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else "apk-network-inventory.txt")
if not ROOT.is_dir():
    raise SystemExit(f"Decoded APK directory not found: {ROOT}")

URL_RE = re.compile(r"(?i)(?:https?|wss?)://[^\s\"'<>\\\\]+")
DOMAIN_RE = re.compile(r"(?i)(?<![a-z0-9_-])(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+(?:com|net|org|app|io|co|tv|me|ly|gg|cn|ru|info|biz|dev|cloud|site|xyz|top|pro|tech|video|download|live|store|online)(?![a-z0-9_-])")
SENSITIVE = re.compile(r"(?i)(token|key|secret|auth|password|sig|signature|expires|policy|credential)=")
FIRST_PARTY_HINTS = ("snapdragon", "bbtt77290.workers.dev")
KNOWN_LEGACY_HINTS = ("snaptube", "thejeu.com", "gdfsnt.com")
SKIP_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".mp4", ".mp3", ".ttf", ".otf"}

hosts = defaultdict(lambda: {"files": set(), "urls": 0, "classification": "external/unclassified"})
errors = []
files_scanned = 0

def classify(host: str) -> str:
    h = host.lower()
    if any(x in h for x in FIRST_PARTY_HINTS):
        return "SnapDragon/first-party candidate"
    if any(x in h for x in KNOWN_LEGACY_HINTS):
        return "legacy SnapTube/provider candidate"
    return "external/unclassified"

for path in sorted(ROOT.rglob("*")):
    if not path.is_file() or path.suffix.lower() in SKIP_SUFFIXES:
        continue
    try:
        raw = path.read_bytes()
        text = raw.decode("utf-8", errors="ignore")
        if len(text.strip()) < 8:
            text = raw.decode("latin-1", errors="ignore")
    except OSError as exc:
        errors.append(f"{path}: {type(exc).__name__}")
        continue
    files_scanned += 1
    found = set()
    for match in URL_RE.finditer(text):
        candidate = match.group(0).rstrip(".,);]}\\\\")
        try:
            host = (urlsplit(candidate).hostname or "").lower()
        except ValueError:
            host = ""
        if host:
            found.add(host)
            hosts[host]["urls"] += 1
    for host in DOMAIN_RE.findall(text):
        found.add(host.lower())
    for host in found:
        hosts[host]["files"].add(str(path.relative_to(ROOT)))
        hosts[host]["classification"] = classify(host)

lines = [
    "SnapDragon decoded APK network destination inventory",
    f"Decoded root: {ROOT}",
    f"Files scanned: {files_scanned}",
    f"Distinct hosts: {len(hosts)}",
    f"Read errors: {len(errors)}",
    "",
    "CLASSIFICATION | HOST | URL occurrences | SOURCE FILES",
]
for host, info in sorted(hosts.items()):
    paths = sorted(info["files"])
    lines.append(f"{info['classification']} | {host} | {info['urls']} | {len(paths)}")
    for source in paths[:12]:
        lines.append(f"  - {source}")
    if len(paths) > 12:
        lines.append(f"  - ... and {len(paths)-12} more files")
if errors:
    lines += ["", "READ ERRORS (must be reviewed)"] + errors
OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
print("\n".join(lines))
if errors:
    raise SystemExit("Network inventory incomplete: one or more files could not be read")
