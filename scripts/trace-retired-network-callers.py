#!/usr/bin/env python3
"""Read-only endpoint caller and network-sink tracing for decoded APKs; includes focused full-method dumps."""
from pathlib import Path
import re
import sys

if len(sys.argv) != 2:
    raise SystemExit("Usage: trace-retired-network-callers.py <decoded-apk-root>")
root = Path(sys.argv[1]).resolve()
if not (root / "AndroidManifest.xml").is_file():
    raise SystemExit(f"Not an Apktool decoded tree: {root}")

targets = {
    "SnapTube config getter M": r"Lo/w89;->M\(\)Ljava/lang/String;",
    "SnapTube telemetry getter N": r"Lo/w89;->N\(\)Ljava/lang/String;",
    "SnapTube initializer H": r"Lo/w89;->H\(\)V",
    "Pangle endpoint getter a": r"Lcom/pgl/ssdk/l0;->a\(\)Ljava/lang/String;",
    "Pangle endpoint getter b": r"Lcom/pgl/ssdk/l0;->b\(\)Ljava/lang/String;",
    "Pangle class": r"Lcom/pgl/ssdk/",
    "InMobi AdConfig": r"Lcom/inmobi/media/core/config/models/AdConfig;",
}
patterns = {name: re.compile(value) for name, value in targets.items()}
sink = re.compile(r"(Ljava/net/URL;->openConnection|Ljava/net/URLConnection;->connect|Ljava/net/HttpURLConnection;->|Lokhttp3/OkHttpClient;->newCall|Lokhttp3/Call;->(execute|enqueue)|Lcom/android/volley/RequestQueue;->add|Landroid/webkit/WebView;->loadUrl|Lorg/apache/http/impl/client/)")
files = sorted(root.glob("smali*/**/*.smali"))
totals = {name: 0 for name in targets}
for path in files:
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    rel = path.relative_to(root).as_posix()
    cls = next((x.strip() for x in lines if x.startswith(".class ")), "<unknown class>")
    methods = []
    active = None
    for i, line in enumerate(lines):
        if line.lstrip().startswith(".method "):
            active = [i, line.strip()]
        elif line.strip() == ".end method" and active is not None:
            methods.append((active[0], i, active[1]))
            active = None
    method_at = {}
    for start, end, signature in methods:
        for idx in range(start, end + 1):
            method_at[idx] = (start, end, signature)
    for number, line in enumerate(lines):
        for name, pattern in patterns.items():
            if not pattern.search(line):
                continue
            totals[name] += 1
            method = method_at.get(number)
            print(f"REF {name} {rel}:{number+1} CLASS={cls} METHOD={method[2] if method else '<fields>'}")
            if method:
                start, end, signature = method
                lo, hi = (start, min(end, start + 180)) if end-start <= 180 else (max(start, number-25), min(end, number+25))
                for idx in range(lo, hi+1):
                    print(f"  {idx+1}: {lines[idx].rstrip()}")
    # Dump complete definitions for the SnapTube bridge and Config methods.
    focused_class = (
        cls.endswith("Lo/w89;")
        or ("Lcom/snapdragon/customer/configs/Config;" in cls or "Lcom/snaptube/premium/configs/Config;" in cls)
        or cls == ".class public final Lcom/inmobi/media/core/config/models/AdConfig;"
        or cls == ".class public Lcom/pgl/ssdk/l0;"
    )
    for start, end, signature in methods:
        focus = (
            focused_class and re.search(r"\b(?:H|M|N|M1|L1)\(", signature)
        ) or (
            rel.startswith("smali") and "/com/pgl/ssdk/" in rel
            and any(sink.search(x) for x in lines[start:end+1])
        )
        if focus:
            print(f"FOCUSED_METHOD {rel}:{start+1} CLASS={cls} METHOD={signature}")
            for idx in range(start, end+1):
                print(f"  {idx+1}: {lines[idx].rstrip()}")

    for number, line in enumerate(lines):
        if sink.search(line):
            method = method_at.get(number)
            print(f"NETWORK_SINK {rel}:{number+1} CLASS={cls} METHOD={method[2] if method else '<fields>'}")
            print("  "+line.strip())

print("SUMMARY " + " ".join(f"{name.replace(' ', '_')}={count}" for name, count in totals.items()))
manifest = (root / "AndroidManifest.xml").read_text(encoding="utf-8", errors="replace")
for marker in ("com.pgl.ssdk", "com.inmobi", "com.bytedance", "com.snaptube"):
    matches = [(i, line.strip()) for i, line in enumerate(manifest.splitlines(), 1) if marker in line.lower()]
    print(f"MANIFEST {marker} references={len(matches)}")
    for i, line in matches[:40]:
        print(f"  AndroidManifest.xml:{i}: {line[:400]}")
print("TRACE COMPLETE (read-only); lifecycle and call reachability still require review.")
