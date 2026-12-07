#!/usr/bin/env python3
"""Find app-owned Smali calls into retired advertising SDK namespaces.

The caller is derived from its decoded Smali path, not a fragile .class regex.
SDK implementation files are excluded from the caller side so internal SDK
calls do not inflate the app integration count.
"""
from collections import Counter
from pathlib import Path
import re
import sys

if len(sys.argv) != 2:
    raise SystemExit("Usage: audit-legacy-ad-call-sites.py <apktool-decoded-root>")

root = Path(sys.argv[1]).resolve()
sdk_prefixes = (
    "Lnet/pubnative/", "Lcom/inmobi/", "Lcom/vungle/",
    "Lcom/bytedance/", "Lcom/bykv/vk/openvk/", "Lcom/mbridge/",
    "Lcom/mobvista/", "Lcom/mintegral/",
)
invoke_re = re.compile(r"^\s*invoke-[^ ]+\s+.*?(L[^;]+;)->([^ (]+)", re.I)
method_re = re.compile(r"(?ms)^\s*(\.method[^\n]*\n)(.*?)(^\s*\.end method\s*$)")
calls = []
refs = []
for path in sorted(root.glob("smali*/**/*.smali")):
    relative = path.relative_to(root)
    parts = relative.parts
    if not parts or not parts[0].startswith("smali"):
        continue
    caller = "L" + "/".join(parts[1:])[:-len(".smali")] + ";"
    if caller.startswith(sdk_prefixes):
        continue
    source = path.read_text(encoding="utf-8", errors="replace")
    for match in method_re.finditer(source):
        header, body = match.group(1).strip(), match.group(2)
        for line_no, line in enumerate(body.splitlines(), 1):
            m = invoke_re.match(line)
            if m and m.group(1).startswith(sdk_prefixes):
                calls.append((relative, caller, header, line_no, line.strip()))
            elif any(prefix in line for prefix in sdk_prefixes):
                refs.append((relative, caller, header, line_no, line.strip()))

for relative, caller, header, line_no, line in calls:
    print(f"APP_TO_LEGACY_AD_SDK_CALL {relative} {caller} {header} body_line={line_no}: {line[:300]}")
for relative, caller, header, line_no, line in refs:
    print(f"APP_LEGACY_AD_SDK_TYPE_REF {relative} {caller} {header} body_line={line_no}: {line[:300]}")
print(f"SUMMARY app_to_legacy_sdk_calls={len(calls)} app_sdk_type_references={len(refs)}")
if calls:
    print("ERROR: app-owned code still invokes retired advertising SDKs.")
    raise SystemExit(2)
