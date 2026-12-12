#!/usr/bin/env python3
"""Inventory network destinations across every decoded APK file.

Scans UTF-8 and UTF-16 text embedded in all decoded files. The full report keeps
hostnames and source paths only; URL paths, query strings, credentials, and
signed URLs are never emitted. Static ad-block entries are classified
separately from code/config URL candidates.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlsplit
import ipaddress
import re

parser = argparse.ArgumentParser()
parser.add_argument("root", nargs="?", default="apk_work")
parser.add_argument("output", nargs="?", default="apk-network-inventory.txt")
parser.add_argument("--strict-legacy", action="store_true",
                    help="fail if any SnapTube-owned host remains outside the ad-block list")
args = parser.parse_args()

ROOT = Path(args.root)
OUT = Path(args.output)
if not ROOT.is_dir():
    raise SystemExit(f"Decoded APK directory not found: {ROOT}")

URL_RE = re.compile(r"""(?i)(?:https?|wss?)://[^\s"'<>\\]+""")
DOMAIN_RE = re.compile(
    r"(?i)(?<![a-z0-9_-])"
    r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+"
    r"(?:com|net|org|app|io|co|tv|me|ly|gg|cn|ru|info|biz|dev|cloud|site|xyz|top|pro|tech|video|download|live|store|online|appspot|firebaseio|wufoo)"
    r"(?![a-z0-9_-])"
)
FIRST_PARTY_HINTS = ("snapdragon", "bbtt77290.workers.dev")
KNOWN_LEGACY_HINTS = (
    "snaptube", "thejeu.com", "gdfsnt.com",
)

def text_views(raw: bytes):
    seen = set()
    for encoding in ("utf-8", "utf-16le", "utf-16be", "latin-1"):
        try:
            value = raw.decode(encoding, errors="ignore")
        except (UnicodeError, LookupError):
            continue
        if value and value not in seen:
            seen.add(value)
            yield value

def is_package_or_intent(host: str) -> bool:
    h = host.lower().strip(".")
    if h.startswith((
        "com.snaptube.", "com.wandoujia.", "com.phoenix.",
        "org.snaptube.", "snaptube.intent.",
    )):
        return True
    return h == "snaptube.intent.action.download"

def valid_host(host: str) -> bool:
    h = host.lower().strip(".")
    if not h or is_package_or_intent(h):
        return False
    try:
        ipaddress.ip_address(h)
        return True
    except ValueError:
        pass
    labels = h.split(".")
    return (
        len(labels) >= 2
        and all(1 <= len(label) <= 63 for label in labels)
        and all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?", label) for label in labels)
    )

def classify(host: str, info: dict) -> str:
    h = host.lower()
    if any(x in h for x in FIRST_PARTY_HINTS):
        return "SnapDragon/first-party candidate"
    if any(x in h for x in KNOWN_LEGACY_HINTS):
        return "legacy SnapTube-owned/provider candidate"
    if info["active_files"]:
        if info["urls"]:
            return "URL-bearing endpoint candidate"
        return "code/config host candidate"
    if info["static_blocklist_files"]:
        return "static ad-block list entry"
    return "embedded domain candidate"

hosts = defaultdict(lambda: {
    "files": set(),
    "active_files": set(),
    "static_blocklist_files": set(),
    "urls": 0,
})
errors = []
files_scanned = 0

for path in sorted(ROOT.rglob("*")):
    if not path.is_file():
        continue
    rel = path.relative_to(ROOT).as_posix()
    is_blocklist = rel == "assets/ad_block_host"
    try:
        raw = path.read_bytes()
    except OSError as exc:
        errors.append(f"{rel}: {type(exc).__name__}")
        continue
    files_scanned += 1

    file_hosts = set()
    file_url_hosts = set()
    for text in text_views(raw):
        for match in URL_RE.finditer(text):
            candidate = match.group(0).rstrip(".,);]}\\")
            try:
                host = (urlsplit(candidate).hostname or "").lower()
            except ValueError:
                host = ""
            if valid_host(host):
                file_hosts.add(host)
                file_url_hosts.add(host)
        for host in DOMAIN_RE.findall(text):
            host = host.lower()
            if valid_host(host):
                file_hosts.add(host)

    for host in file_hosts:
        info = hosts[host]
        info["files"].add(rel)
        if is_blocklist and host not in file_url_hosts:
            info["static_blocklist_files"].add(rel)
        else:
            info["active_files"].add(rel)
        if host in file_url_hosts:
            info["urls"] += 1

legacy = []
for host, info in hosts.items():
    if any(x in host.lower() for x in KNOWN_LEGACY_HINTS):
        if any(source != "assets/ad_block_host" for source in info["files"]):
            legacy.append(host)

ordered = sorted(
    hosts.items(),
    key=lambda item: (
        0 if item[1]["active_files"] and any(x in item[0] for x in KNOWN_LEGACY_HINTS) else
        1 if item[1]["active_files"] else 2,
        item[0],
    ),
)

lines = [
    "SnapDragon decoded APK network destination inventory",
    f"Decoded root: {ROOT}",
    f"Files scanned: {files_scanned}",
    f"Distinct host candidates: {len(hosts)}",
    f"URL-bearing host candidates: {sum(1 for _, v in hosts.items() if v['urls'])}",
    f"Static ad-block-only entries: {sum(1 for _, v in hosts.items() if v['static_blocklist_files'] and not v['active_files'])}",
    f"Legacy SnapTube-owned/provider candidates outside ad-block list: {len(legacy)}",
    f"Read errors: {len(errors)}",
    "",
    "CLASSIFICATION | HOST | URL occurrences | SOURCE FILES",
]
for host, info in ordered:
    label = classify(host, info)
    paths = sorted(info["files"])
    lines.append(f"{label} | {host} | {info['urls']} | {len(paths)}")
    for source in paths[:12]:
        lines.append(f"  - {source}")
    if len(paths) > 12:
        lines.append(f"  - ... and {len(paths)-12} more files")

if errors:
    lines += ["", "READ ERRORS (must be reviewed)"] + errors

OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")

summary = [
    "APK network inventory summary",
    f"Files scanned: {files_scanned}",
    f"Distinct host candidates: {len(hosts)}",
    f"URL-bearing host candidates: {sum(1 for _, v in hosts.items() if v['urls'])}",
    f"Static ad-block-only entries: {sum(1 for _, v in hosts.items() if v['static_blocklist_files'] and not v['active_files'])}",
    f"Legacy SnapTube-owned/provider candidates outside ad-block list: {len(legacy)}",
    f"Read errors: {len(errors)}",
    "",
    "Legacy host candidates:",
]
for host in sorted(legacy):
    info = hosts[host]
    summary.append(f"- {host} | URLs={info['urls']} | files={len(info['files'])}")
    for source in sorted(info["files"])[:8]:
        summary.append(f"  - {source}")
summary += ["", f"Full inventory: {OUT}"]
print("\n".join(summary))

if errors:
    raise SystemExit("Network inventory incomplete: one or more files could not be read")
if args.strict_legacy and legacy:
    raise SystemExit(f"Legacy SnapTube-owned/provider hosts remain: {len(legacy)}")
