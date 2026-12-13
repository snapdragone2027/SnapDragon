#!/usr/bin/env python3
"""Trace each snaptubeapp.com literal to its containing method and direct callers."""
from pathlib import Path
import re
import sys

root = Path(sys.argv[1] if len(sys.argv) > 1 else "apk_work")
files = sorted(root.glob("smali*/**/*.smali"))
method_name_re = re.compile(r"^\.method\s+.*?\s([^\s(]+)\(")
literal_re = re.compile(r"const-string(?:/jumbo)?\s+[^,]+,\s*.*snaptubeapp\.com", re.I)
invoke_re = re.compile(r"\binvoke-[\w/-]+\s+\{[^}]*\},\s*(L[^;]+;)->([^(]+)\(")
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
    class_path = parts[1] if len(parts) == 2 else rel
    class_desc = "L" + class_path[:-6] + ";"
    current = None
    body = []
    start = 0

    def save_method():
        if current is None:
            return
        match = method_name_re.search(current)
        if not match:
            return
        name = match.group(1)
        key = (class_desc, name)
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

for (owner, name), hits in sorted(groups.items()):
    print("\n" + "=" * 100)
    print(f"TARGET_METHOD {owner}->{name}")
    for rel, no, literal in hits:
        print(f"  LITERAL {rel}:{no}: {literal}")
    method_data = method_index.get((owner, name))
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
        caller_method = "<outside method>"
        for no, line in enumerate(lines, 1):
            if line.startswith(".method "):
                caller_method = line.strip()
            match = invoke_re.search(line)
            if match and match.group(1) == owner and match.group(2) == name:
                if method_data and path.relative_to(root).as_posix() == method_data[0]:
                    end = method_data[1] + len(method_data[2])
                    if method_data[1] <= no <= end:
                        continue
                callers.append((path.relative_to(root).as_posix(), no, caller_method, line.strip()))
    print(f"DIRECT_CALL_SITES={len(callers)}")
    for rel, no, caller, line in callers[:40]:
        print(f"    CALLER {rel}:{no} {caller}")
        print(f"      {line}")
    if len(callers) > 40:
        print(f"    ... {len(callers)-40} more direct call sites omitted")

print("\nTRACE_COMPLETE")
