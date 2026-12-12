#!/usr/bin/env python3
"""Trace SnapTube-owned network strings to enclosing Smali methods and assets.

This is a static string-to-method inventory, not a runtime reachability proof.
URL query strings and credential-like values are redacted.
"""
from __future__ import annotations

from pathlib import Path
from urllib.parse import urlsplit
import re
import sys

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else "apk_work")
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else "legacy-network-call-sites.txt")
if not ROOT.is_dir():
    raise SystemExit(f"Decoded APK directory not found: {ROOT}")

LEGACY_SUFFIXES = (
    "snaptube.app", "thejeu.com", "gdfsnt.com", "snaptube.com",
    "snaptube.in", "snaptubeapp.com", "snaptubevideo.com",
    "snaptube-br.com", "snaptube.tv", "snaptube-eb104.appspot.com",
    "snaptube-eb104.firebaseio.com",
)
HOST_RE = re.compile(r"(?i)(?:[a-z0-9-]+\.)*(?:" + "|".join(re.escape(x) for x in LEGACY_SUFFIXES) + r")")
URL_RE = re.compile(r"""(?i)(?:https?|wss?)://[^\s"'<>\\]+""")
SECRET_RE = re.compile(r"(?i)\b(token|secret|password|authorization|api[_-]?key|signature|sig)=([^&\s\"']+)")

def redact_line(line: str) -> str:
    def clean_url(match):
        raw = match.group(0).rstrip(".,);]}\\")
        try:
            u = urlsplit(raw)
            host = u.hostname or ""
            return f"{u.scheme}://{host}{u.path}" if host else "<redacted-url>"
        except ValueError:
            return "<redacted-url>"
    line = URL_RE.sub(clean_url, line)
    return SECRET_RE.sub(lambda m: m.group(1) + "=<redacted>", line)

def decode_file(path: Path) -> str:
    raw = path.read_bytes()
    text = raw.decode("utf-8", errors="replace")
    if HOST_RE.search(text):
        return text
    for encoding in ("utf-16le", "utf-16be"):
        candidate = raw.decode(encoding, errors="ignore")
        if HOST_RE.search(candidate):
            return candidate
    return text

report = [
    "SnapTube-owned network call-site trace",
    f"Decoded root: {ROOT}",
]
method_count = 0
asset_count = 0
read_errors = []

for path in sorted(ROOT.rglob("*")):
    if not path.is_file():
        continue
    rel = path.relative_to(ROOT).as_posix()
    try:
        text = decode_file(path)
    except OSError as exc:
        read_errors.append(f"{rel}: {type(exc).__name__}")
        continue
    lines = text.splitlines()
    if path.suffix.lower() == ".smali":
        class_desc = next((line.split()[-1] for line in lines if line.startswith(".class ")), "")
        method_start = None
        body = []
        outside_hits = []
        for idx, line in enumerate(lines):
            if line.startswith(".method "):
                method_start = idx
                body = [line]
                continue
            if method_start is not None:
                body.append(line)
                if line.strip() == ".end method":
                    hits = [(n, value) for n, value in enumerate(body, start=method_start) if HOST_RE.search(value)]
                    if hits:
                        method_count += 1
                        report += [
                            "",
                            f"FILE: {rel}",
                            f"CLASS: {class_desc}",
                            f"METHOD: {body[0].strip()}",
                            f"LINES: {method_start+1}-{idx+1}",
                        ]
                        if len(body) <= 120:
                            report += [f"{method_start+n+1}: {redact_line(value)}" for n, value in enumerate(body)]
                        else:
                            for hit_line, _ in hits:
                                lo, hi = max(method_start, hit_line-4), min(idx, hit_line+4)
                                report.append(f"--- host hit at line {hit_line+1} ---")
                                report += [f"{k+1}: {redact_line(lines[k])}" for k in range(lo, hi+1)]
                    method_start = None
                    body = []
            elif HOST_RE.search(line):
                outside_hits.append((idx, line))
        for idx, line in outside_hits:
            asset_count += 1
            report += [
                "",
                f"STATIC FIELD/CLASS STRING: {rel}:{idx+1}",
                f"  {redact_line(line.strip())}",
            ]
    else:
        for idx, line in enumerate(lines):
            if HOST_RE.search(line):
                asset_count += 1
                if asset_count <= 1600:
                    report += [
                        "",
                        f"ASSET/RESOURCE: {rel}:{idx+1}",
                        *[f"  {redact_line(x.strip())}" for x in lines[max(0,idx-1):min(len(lines),idx+2)]],
                    ]

report += [
    "",
    f"Smali methods containing legacy host strings: {method_count}",
    f"Asset/resource/static-field hits: {asset_count}",
    f"Read errors: {len(read_errors)}",
]
if asset_count > 1600:
    report.append(f"Asset/resource output capped at 1600 of {asset_count} hits.")
if read_errors:
    report += ["", "=== READ ERRORS ==="] + read_errors

OUT.write_text("\n".join(report) + "\n", encoding="utf-8")
print(
    f"Legacy network trace written: {OUT}; "
    f"{method_count} Smali methods, {asset_count} asset/resource/static-field hits, "
    f"{len(read_errors)} read errors."
)
if read_errors:
    raise SystemExit("Legacy endpoint trace incomplete due to read errors")
