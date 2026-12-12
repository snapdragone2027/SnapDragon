#!/usr/bin/env python3
"""Report exact Smali method/initializer contexts for retired network endpoints.

This is diagnostic only: it never edits the decoded APK or suppresses a gate.
"""
from pathlib import Path
import re
import sys

if len(sys.argv) != 3:
    raise SystemExit("Usage: report-legacy-network-hosts.py <decoded-root> <output-file>")

root = Path(sys.argv[1])
out = Path(sys.argv[2])
if not (root / "AndroidManifest.xml").is_file():
    raise SystemExit(f"Not an Apktool decoded tree: {root}")

patterns = {
    "SnapTube telemetry/backend": re.compile(
        r"(?i)(?:a\.gdfsnt\.com|staging\.api\.snaptube\.app|api\.thejeu\.com|online-config\.thejeu\.com|push\.thejeu\.com|upgrade\.thejeu\.com)"
    ),
    "Pangle": re.compile(
        r"(?i)(?:ssdk-va\.pangle\.io|ssdk-sg\.pangle\.io|api16-access-sg\.pangle\.io|mediation-sg\.pangle\.io)"
    ),
    "InMobi": re.compile(r"(?i)(?:ads\.inmobi\.com|api\.inmobi\.com)"),
    "Vungle/PubNative/Mintegral": re.compile(
        r"(?i)(?:api\.vungle\.com|adx\.ads\.vungle\.com|api\.pubnative\.net|api\.mintegral\.com)"
    ),
}

reports = []
totals = {key: 0 for key in patterns}
for path in sorted(root.glob("smali*/**/*.smali")):
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError as exc:
        reports.append(f"READ ERROR {path}: {exc}")
        continue
    class_line = next((line.strip() for line in lines if line.startswith(".class ")), "<class unknown>")
    method_ranges = []
    start = None
    for i, line in enumerate(lines):
        if line.startswith(".method "):
            start = i
        elif start is not None and line.strip() == ".end method":
            method_ranges.append((start, i))
            start = None
    for category, pattern in patterns.items():
        hit_lines = [i for i, line in enumerate(lines) if pattern.search(line)]
        for hit in hit_lines:
            totals[category] += 1
            enclosing = next(((a, b) for a, b in method_ranges if a <= hit <= b), None)
            if enclosing:
                a, b = enclosing
                scope = lines[a].strip()
                lo, hi = max(a, hit - 6), min(b, hit + 6)
            else:
                scope = "<class/field initializer or static data>"
                lo, hi = max(0, hit - 6), min(len(lines) - 1, hit + 6)
            reports.append(
                f"\n[{category}] {path.relative_to(root)}:{hit + 1}\n"
                f"CLASS: {class_line}\nSCOPE: {scope}\n"
                + "\n".join(f"{n + 1}: {lines[n]}" for n in range(lo, hi + 1))
            )

header = [
    "SnapDragon retired-network endpoint diagnostics (read-only)",
    f"Decoded root: {root}",
    "A matching string is evidence of a code/data reference, not by itself proof of a live request.",
    *(f"{category}: {totals[category]} matching lines" for category in patterns),
]
out.write_text("\n".join(header + reports) + "\n", encoding="utf-8")
print("\n".join(header))
print(f"Detailed report: {out}")
print("\\n".join(reports))
