#!/usr/bin/env python3
"""Verify that legacy SnapTube identity references are absent from decoded text.

This audit runs after the migration script. It reports any remaining textual
brand/domain references and suspicious legacy filenames for build artifacts.
"""
from pathlib import Path
import re, sys

root = Path(sys.argv[1] if len(sys.argv) > 1 else "apk_work")
out = Path(sys.argv[2] if len(sys.argv) > 2 else "reports/customer-brand-audit.txt")
terms = re.compile(r"snaptube|snap\s*tube", re.IGNORECASE)
text_ext = {
    ".xml", ".smali", ".json", ".txt", ".properties", ".yml", ".yaml",
    ".html", ".htm", ".js", ".css", ".kt", ".java", ".cfg", ".ini",
    ".xml", ".plist", ".gradle", ".mf"
}
rows = []
for p in sorted(root.rglob("*")):
    if not p.is_file():
        continue
    rel = p.relative_to(root).as_posix()
    if terms.search(p.name):
        rows.append(f"[FILENAME] {rel}")
    if p.suffix.lower() not in text_ext:
        continue
    try:
        lines = p.read_text(encoding="utf-8").splitlines()
    except (UnicodeDecodeError, OSError):
        continue
    for n, line in enumerate(lines, 1):
        if terms.search(line):
            # Keep reports useful without dumping very long encoded/minified lines.
            sample = line.strip()
            if len(sample) > 260:
                sample = sample[:257] + "..."
            rows.append(f"[CONTENT] {rel}:{n}: {sample}")

out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(
    "SnapDragon customer branding audit\n"
    "Legacy identity hits are classified for manual-safe handling; this report does not modify files.\n"
    f"Total hits: {len(rows)}\n\n" + "\n".join(rows) + "\n",
    encoding="utf-8"
)
print(f"Brand audit complete: {len(rows)} legacy identity hits recorded in {out}")
