#!/usr/bin/env bash
# Server redirect layer only: legacy backend and telemetry hosts -> SnapDragon Worker.
set -euo pipefail
WORK="${1:-apk_work}"
[[ -d "$WORK" ]] || { echo "ERROR: missing decoded directory: $WORK"; exit 1; }

python3 - "$WORK" <<'PY'
import sys
from pathlib import Path

root = Path(sys.argv[1])
hosts = (
    "staging.api.snaptube.app",
    "api.thejeu.com",
    "online-config.thejeu.com",
    "push.thejeu.com",
    "upgrade.thejeu.com",
)
worker = "snapdragon.bbtt77290.workers.dev"
changed = {host: 0 for host in hosts}
gdfsnt_changed = 0

for path in root.rglob("*"):
    if not path.is_file() or path.suffix.lower() not in {".smali", ".xml"}:
        continue
    try:
        original = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        continue
    updated = original
    for host in hosts:
        count = updated.count(host)
        if count:
            changed[host] += count
            updated = updated.replace(host, worker)

    # Redirect the observed telemetry/config host in every Smali file.
    if path.suffix.lower() == ".smali":
        gdfsnt_changed += updated.count("a.gdfsnt.com")
        updated = updated.replace("http://a.gdfsnt.com", "https://" + worker)
        updated = updated.replace("https://a.gdfsnt.com", "https://" + worker)
        updated = updated.replace("a.gdfsnt.com", worker)

    if updated != original:
        path.write_text(updated, encoding="utf-8")

for host, count in changed.items():
    print(f"redirected {host}: {count} occurrence(s)")
print(f"redirected a.gdfsnt.com in Smali: {gdfsnt_changed} occurrence(s)")

remaining = []
for path in root.rglob("*"):
    if path.is_file() and path.suffix.lower() in {".smali", ".xml"}:
        try:
            data = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for host in hosts:
            if host in data:
                remaining.append((str(path), host))
        if path.suffix.lower() == ".smali" and "a.gdfsnt.com" in data:
            remaining.append((str(path), "a.gdfsnt.com"))

if remaining:
    for path, host in remaining[:30]:
        print(f"ERROR: legacy host remains: {host} in {path}")
    raise SystemExit(1)

print(f"Server redirect applied: listed legacy hosts now target {worker}")
PY
