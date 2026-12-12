#!/usr/bin/env python3
"""Read-only caller tracing for retired SnapTube/Pangle/InMobi endpoint providers."""
from pathlib import Path
import re
import sys

if len(sys.argv) != 2:
    raise SystemExit("Usage: trace-retired-network-callers.py <decoded-apk-root>")
root = Path(sys.argv[1]).resolve()
if not (root / "AndroidManifest.xml").is_file():
    raise SystemExit(f"Not an Apktool decoded tree: {root}")

targets = {
    "SnapTube config getter M": (r"Lo/w89;->M\(\)Ljava/lang/String;",),
    "SnapTube telemetry getter N": (r"Lo/w89;->N\(\)Ljava/lang/String;",),
    "Pangle endpoint getter a": (r"Lcom/pgl/ssdk/l0;->a\(\)Ljava/lang/String;",),
    "Pangle endpoint getter b": (r"Lcom/pgl/ssdk/l0;->b\(\)Ljava/lang/String;",),
    "InMobi AdConfig class": (r"Lcom/inmobi/media/core/config/models/AdConfig;",),
}
patterns = {name: re.compile("|".join(values)) for name, values in targets.items()}
method_re = re.compile(r"(?m)^\s*\.method\b[^\n]*")
files = sorted(root.glob("smali*/**/*.smali"))
totals = {name: 0 for name in targets}
for path in files:
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    rel = path.relative_to(root).as_posix()
    cls = next((x.strip() for x in lines if x.startswith(".class ")), "<unknown class>")
    active_method = "<class initializer / fields>"
    for number, line in enumerate(lines, 1):
        if line.lstrip().startswith(".method "):
            active_method = line.strip()
        for name, pattern in patterns.items():
            if pattern.search(line):
                totals[name] += 1
                lo, hi = max(0, number - 2), min(len(lines), number + 2)
                print(f"REF {name} {rel}:{number} CLASS={cls} METHOD={active_method}")
                for idx in range(lo, hi):
                    print(f"  {idx+1}: {lines[idx].strip()}")
        if line.strip() == ".end method":
            active_method = "<class initializer / fields>"

print("SUMMARY " + " ".join(f"{name.replace(' ', '_')}={count}" for name, count in totals.items()))
manifest = (root / "AndroidManifest.xml").read_text(encoding="utf-8", errors="replace")
for marker in ("com.pgl.ssdk", "com.inmobi", "com.bytedance", "com.snaptube"):
    matches = [(i, line.strip()) for i, line in enumerate(manifest.splitlines(), 1) if marker in line.lower()]
    print(f"MANIFEST {marker} references={len(matches)}")
    for i, line in matches[:30]:
        print(f"  AndroidManifest.xml:{i}: {line[:300]}")
print("TRACE COMPLETE (read-only). A reference proves reachability only at the listed call/type site; inspect enclosing method and lifecycle before classifying a network request.")
