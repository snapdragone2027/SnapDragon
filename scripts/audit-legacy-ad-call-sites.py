#!/usr/bin/env python3
"""Find calls into retired ad SDK namespaces from app-owned Smali code.

SDK implementation classes are deliberately excluded as callers: their internal
constructors and methods are not evidence that the app invokes an ad network.
"""
from pathlib import Path
import re
import sys

if len(sys.argv) != 2:
    raise SystemExit("Usage: audit-legacy-ad-call-sites.py <apktool-decoded-root>")

root = Path(sys.argv[1]).resolve()
sdk_prefixes = (
    "Lnet/pubnative/", "Lcom/inmobi/", "Lcom/vungle/",
    "Lcom/bytedance/", "Lcom/bykv/", "Lcom/mbridge/",
    "Lcom/mobvista/", "Lcom/mintegral/",
)
invoke_re = re.compile(r"^\s*invoke-[^ ]+\s+.*?(L[^;]+;)->([^ (]+)", re.I)
method_re = re.compile(r"(?ms)^(\s*\.method[^\n]*\n)(.*?)(^\s*\.end method\s*$)")
calls = []
refs = []

for path in sorted(root.glob("smali*/**/*.smali")):
    source = path.read_text(encoding="utf-8", errors="replace")
    descriptor_match = re.search(r"(?m)^\.class\s+[^\n]*?\s(L[^;]+;)", source)
    caller = descriptor_match.group(1) if descriptor_match else ""
    if caller.startswith(sdk_prefixes):
        continue
    for match in method_re.finditer(source):
        header, body = match.group(1).strip(), match.group(2)
        for line_no, line in enumerate(body.splitlines(), 1):
            m = invoke_re.match(line)
            if m and m.group(1).startswith(sdk_prefixes):
                calls.append((path, caller, header, line_no, line.strip()))
            elif any(prefix in line for prefix in sdk_prefixes):
                refs.append((path, caller, header, line_no, line.strip()))

for path, caller, header, line_no, line in calls:
    print(f"EXTERNAL_SDK_CALL {path.relative_to(root)} {caller} {header} body_line={line_no}: {line[:300]}")
for path, caller, header, line_no, line in refs:
    print(f"SDK_TYPE_REFERENCE {path.relative_to(root)} {caller} {header} body_line={line_no}: {line[:300]}")
print(f"SUMMARY external_sdk_calls={len(calls)} app_method_sdk_type_references={len(refs)}")
