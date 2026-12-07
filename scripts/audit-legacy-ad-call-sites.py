#!/usr/bin/env python3
"""Report executable Smali call sites that still mention retired ad networks."""
from pathlib import Path
import re
import sys

if len(sys.argv) != 2:
    raise SystemExit("Usage: audit-legacy-ad-call-sites.py <apktool-decoded-root>")

root = Path(sys.argv[1]).resolve()
patterns = re.compile(
    r"(?i)(pubnative|inmobi|vungle|pangle|mintegral|bytedance|bykv|mbridge|"
    r"Lcom/inmobi/|Lcom/vungle/|Lnet/pubnative/|Lcom/bytedance/|Lcom/mbridge/)"
)
direct_sdk_call = re.compile(
    r"(?i)^\s*invoke-[^ ]+\s+.*L(?:com/inmobi|com/vungle|net/pubnative|"
    r"com/bytedance|com/mbridge|com/bykv)/"
)
method_re = re.compile(r"(?ms)^(\s*\.method[^\n]*\n)(.*?)(^\s*\.end method\s*$)")
files = sorted(root.glob("smali*/**/*.smali"))
method_count = 0
direct_count = 0

for path in files:
    source = path.read_text(encoding="utf-8", errors="replace")
    descriptor_match = re.search(r"(?m)^\.class\s+[^\n]*?\s(L[^;]+;)", source)
    descriptor = descriptor_match.group(1) if descriptor_match else "<unknown>"
    for match in method_re.finditer(source):
        header, body = match.group(1).strip(), match.group(2)
        if not patterns.search(body):
            continue
        strings = [
            (i, line.strip()) for i, line in enumerate(body.splitlines(), 1)
            if patterns.search(line)
        ]
        invokes = [
            (i, line.strip()) for i, line in enumerate(body.splitlines(), 1)
            if direct_sdk_call.search(line)
        ]
        method_count += 1
        direct_count += len(invokes)
        print(f"METHOD {path.relative_to(root)} {descriptor} {header}")
        for line_no, line in strings[:12]:
            print(f"  LEGACY_REF body_line={line_no}: {line[:260]}")
        for line_no, line in invokes[:20]:
            print(f"  DIRECT_SDK_INVOKE body_line={line_no}: {line[:260]}")
        if not invokes:
            print("  DIRECT_SDK_INVOKE: none in this method")
print(f"SUMMARY methods_with_legacy_refs={method_count} direct_sdk_invokes={direct_count}")
