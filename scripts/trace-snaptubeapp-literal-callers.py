#!/usr/bin/env python3
"""Trace every literal snaptubeapp.com Smali method and its direct callers."""
from pathlib import Path
import re
import sys

root = Path(sys.argv[1] if len(sys.argv) > 1 else "apk_work")
files = sorted(root.glob("smali*/**/*.smali"))
method_re = re.compile(r"^\\s*\\.method\\s+.*?\\s([^\\s(]+)\\((.*)$")
literal_re = re.compile(r"const-string(?:/jumbo)?\\s+[^,]+,\\s*.*snaptubeapp\\.com", re.I)
invoke_re = re.compile(r"\\binvoke-[\\w/-]+\\s+\\{[^}]*\\},\\s*(L[^;]+;)->([^ (]+)\\(")
interesting_re = re.compile(r"const-string|invoke-|move-result|check-cast|new-instance|return|if-|Uri;->|Intent;->|startActivity|WebView|loadUrl|setData|appendQueryParameter", re.I)

records = []
method_index = {}
for path in files:
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        continue
    rel = path.relative_to(root).as_posix()
    parts = rel.split("/", 1)
    class_desc = "L" + (parts[1] if len(parts) == 2 else rel)
    class_desc = class_desc[:-6] + ";" if class_desc.endswith(".smali") else class_desc
    current = None
    body = []
    start = 0
    def save_method():
        if current is None:
            return
        key = (class_desc, current)
        method_index[key] = (rel, start, list(body))
        for no, line in body:
            if literal_re.search(line):
                records.append((key, rel, no, line.strip()))
    for no, line in enumerate(lines, 1):
        if line.startswith(".method "):
            save_method()
            current = line.strip()
            start = no
            body = [(no, line)]
        elif current is not None:
            body.append((no, line))
            if line.startswith(".end method"):
                save_method()
                current = None
                body = []
    save_method()

print(f"FILES_SCANNED={len(files)}")
print(f"LITERAL_OCCURRENCES={len(records)}")
groups = {}
for key, rel, no, literal in records:
    groups.setdefault(key, []).append((rel, no, literal))

for (owner, signature), hits in sorted(groups.items()):
    print("\n" + "=" * 100)
    print(f"TARGET_METHOD {owner}->{signature}")
    for rel, no, literal in hits:
        print(f"  LITERAL {rel}:{no}: {literal}")
    method_data = method_index.get((owner, signature))
    if method_data:
        rel, start, body = method_data
        selected = [(n, line.strip()) for n, line in body if interesting_re.search(line)]
        print(f"  METHOD_CONTEXT {rel}:{start} relevant_instructions={len(selected)}")
        for n, line in selected[:100]:
            print(f"    {n}: {line}")
        if len(selected) > 100:
            print(f"    ... {len(selected)-100} more relevant instructions omitted")
    callers = []
    for path in files:
        try:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        current_method = "<outside method>"
        for no, line in enumerate(lines, 1):
            if line.startswith(".method "):
                current_method = line.strip()
            if f"{owner}->{signature.split('(')[0]}(" in line and not (path.relative_to(root).as_posix() == method_data[0] and no >= method_data[1] and no <= method_data[1] + (len(method_data[2]) if method_data else 0)):
                if invoke_re.search(line):
                    callers.append((path.relative_to(root).as_posix(), no, current_method, line.strip()))
    print(f"  DIRECT_CALL_SITES={len(callers)}")
    for rel, no, caller, line in callers[:40]:
        print(f"    CALLER {rel}:{no} {caller}")
        print(f"      {line}")
    if len(callers) > 40:
        print(f"    ... {len(callers)-40} more direct call sites omitted")
print("\nTRACE_COMPLETE")
