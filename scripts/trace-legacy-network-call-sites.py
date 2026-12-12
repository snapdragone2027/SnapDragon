#!/usr/bin/env python3
"""Trace SnapTube-owned network strings to their enclosing Smali methods and assets.

This is a static call-site inventory, not a runtime reachability proof. URL query
strings and credential-like values are redacted before writing the report.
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
            if not host:
                return "<redacted-url>"
            return f"{u.scheme}://{host}{u.path}"
        except ValueError:
            return "<redacted-url>"
    line = URL_RE.sub(clean_url, line)
    line = SECRET_RE.sub(lambda m: m.group(1) + "=<redacted>", line)
    return line

def read_text(path: Path):
    raw = path.read_bytes()
    if path.suffix.lower() in {".smali", ".xml", ".json", ".js", ".html", ".txt", ".properties", ".cfg"}:
        return raw.decode("utf-8", errors="replace")
    for enc in ("utf-8", "utf-16le", "utf-16be"):
        text = raw.decode(enc, errors="ignore")
        if HOST_RE.search(text):
            return text
    return ""

smali_files = sorted(ROOT.rglob("*.smali"))
smali_lines = {}
method_hits = []
asset_hits = []
read_errors = []

for path in sorted(ROOT.rglob("*")):
    if not path.is_file():
        continue
    rel = path.relative_to(ROOT).as_posix()
    try:
        text = read_text(path)
    except OSError as exc:
        read_errors.append(f"{rel}: {type(exc).__name__}")
        continue
    if not text:
        continue
    lines = text.splitlines()
    if path.suffix.lower() == ".smali":
        smali_lines[path] = lines
        class_desc = next((line.split()[-1] for line in lines if line.startswith(".class ")), "")
        i = 0
        while i < len(lines):
            if not lines[i].startswith(".method "):
                i += 1
                continue
            start = i
            end = next((j for j in range(i + 1, len(lines)) if lines[j].strip() == ".end method"), min(len(lines) - 1, i + 120))
            body = lines[start:end + 1]
            hits = [(n, line) for n, line in enumerate(body, start=start) if HOST_RE.search(line)]
            if hits:
                header = lines[start].strip()
                method_match = re.search(r"\s([^\s(]+)\(", header)
                method_name = method_match.group(1) if method_match else ""
                method_hit = {
                    "path": rel, "class": class_desc, "header": header,
                    "name": method_name, "start": start, "end": end,
                    "hits": hits, "body": body,
                }
                method_hits.append(method_hit)
            i = end + 1
    else:
        for idx, line in enumerate(lines):
            if HOST_RE.search(line):
                context = lines[max(0, idx - 1):min(len(lines), idx + 2)]
                asset_hits.append((rel, idx + 1, [redact_line(x.strip()) for x in context]))

# Build a bounded caller index for methods that contain legacy hosts.
caller_hits = {id(m): [] for m in method_hits}
for path, lines in smali_lines.items():
    rel = path.relative_to(ROOT).as_posix()
    for m in method_hits:
        if not m["class"] or not m["name"]:
            continue
        needle = f"{m['class']}->{m['name']}("
        if path == ROOT / m["path"]:
            continue
        for idx, line in enumerate(lines):
            if needle in line:
                enclosing = next((lines[j].strip() for j in range(idx, -1, -1) if lines[j].startswith(".method ")), "<unknown method>")
                bucket = caller_hits[id(m)]
                if len(bucket) < 20:
                    bucket.append(f"{rel}:{idx+1} | {enclosing} | {line.strip()}")

report = [
    "SnapTube-owned network call-site trace",
    f"Decoded root: {ROOT}",
    f"Smali files scanned: {len(smali_files)}",
    f"Methods containing legacy host strings: {len(method_hits)}",
    f"Non-Smali asset/resource line hits: {len(asset_hits)}",
    f"Read errors: {len(read_errors)}",
    "",
    "=== Smali methods containing SnapTube-owned host strings ===",
]
for m in method_hits:
    report += [
        "",
        f"FILE: {m['path']}",
        f"CLASS: {m['class']}",
        f"METHOD: {m['header']}",
        f"LINES: {m['start']+1}-{m['end']+1}",
    ]
    body = m["body"]
    if len(body) <= 120:
        report += [f"{m['start']+n+1}: {redact_line(line)}" for n, line in enumerate(body)]
    else:
        for n, line in m["hits"]:
            lo, hi = max(m["start"], n - 4), min(m["end"], n + 4)
            report.append(f"--- host hit at line {n+1} ---")
            report += [f"{k+1}: {redact_line(m['body'][k-m['start']])}" for k in range(lo, hi + 1)]
    callers = caller_hits[id(m)]
    report.append(f"CALLERS SHOWN: {len(callers)}")
    report += [f"  {x}" for x in callers]

report += ["", "=== Assets/resources/configuration containing SnapTube-owned hosts ==="]
for rel, line_no, context in asset_hits[:1200]:
    report.append(f"{rel}:{line_no}")
    report += [f"  {line}" for line in context]
if len(asset_hits) > 1200:
    report.append(f"Asset output capped at 1200 of {len(asset_hits)} hits.")

if read_errors:
    report += ["", "=== READ ERRORS ==="] + read_errors

OUT.write_text("\n".join(report) + "\n", encoding="utf-8")
print(
    f"Legacy network trace written: {OUT}; "
    f"{len(method_hits)} Smali methods, {len(asset_hits)} asset/resource hits, "
    f"{len(read_errors)} read errors."
)
if read_errors:
    raise SystemExit("Legacy endpoint trace incomplete due to read errors")
