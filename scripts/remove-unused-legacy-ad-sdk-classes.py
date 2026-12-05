#!/usr/bin/env python3
"""Remove unreachable legacy ad-network SDK classes from an Apktool tree.

Only the retired mediation namespaces are candidates. A candidate class is kept
when reachable from non-legacy application code, manifest/resources, or another
kept class. This avoids deleting shared classes still used by the app.
"""
from pathlib import Path
import re
import sys

if len(sys.argv) != 2:
    raise SystemExit("Usage: remove-unused-legacy-ad-sdk-classes.py <apktool-decoded-root>")

root = Path(sys.argv[1]).resolve()
if not (root / "AndroidManifest.xml").is_file():
    raise SystemExit(f"Not an Apktool decoded tree: {root}")

prefixes = (
    "Lnet/pubnative/",
    "Lcom/inmobi/",
    "Lcom/vungle/",
    "Lcom/bytedance/",
    "Lcom/mbridge/msdk/",
)
smali_files = sorted(root.glob("smali*/**/*.smali"))
class_to_file = {}
source_class = {}
for path in smali_files:
    source = path.read_text(encoding="utf-8", errors="replace")
    match = re.search(r"(?m)^\.class\s+[^\n]*?\s(L[^;]+;)", source)
    if not match:
        continue
    descriptor = match.group(1)
    class_to_file[descriptor] = path
    source_class[path] = descriptor

candidates = {d for d in class_to_file if d.startswith(prefixes)}
if not candidates:
    print("No retired ad SDK classes found in the decoded APK.")
    raise SystemExit(0)

descriptor_re = re.compile(r"L[0-9A-Za-z_$./-]+;")
dotted_re = re.compile(r"(?<![A-Za-z0-9_$])(?:[A-Za-z_$][A-Za-z0-9_$]*\.)+[A-Za-z_$][A-Za-z0-9_$]*(?![A-Za-z0-9_$])")
edges = {d: set() for d in candidates}
reachable = set()

# All non-candidate application classes are roots. Their references keep only
# the portions of the old SDK that remain genuinely shared/required.
for path, descriptor in source_class.items():
    source = path.read_text(encoding="utf-8", errors="replace")
    refs = set(descriptor_re.findall(source))
    refs.update("L" + x.replace(".", "/") + ";" for x in dotted_re.findall(source))
    targets = {r for r in refs if r in candidates}
    if descriptor in candidates:
        edges[descriptor].update(targets)
    else:
        reachable.update(targets)

# Manifest and resources can name classes without a Smali invoke/reference.
for path in root.rglob("*"):
    if not path.is_file() or path.suffix == ".smali":
        continue
    if path.suffix.lower() not in {".xml", ".json", ".txt", ".properties"} and path.name != "AndroidManifest.xml":
        continue
    try:
        content = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        continue
    refs = set(descriptor_re.findall(content))
    refs.update("L" + x.replace(".", "/") + ";" for x in dotted_re.findall(content))
    reachable.update(r for r in refs if r in candidates)

# Traverse candidate-to-candidate references from externally reachable roots.
stack = list(reachable)
while stack:
    current = stack.pop()
    for target in edges.get(current, ()):
        if target not in reachable:
            reachable.add(target)
            stack.append(target)

removed = sorted(candidates - reachable)
for descriptor in removed:
    class_to_file[descriptor].unlink()

print("Legacy ad SDK class audit:")
for prefix in prefixes:
    group = {d for d in candidates if d.startswith(prefix)}
    kept_group = group & reachable
    removed_group = group - reachable
    print(f"  {prefix}: total={len(group)} retained={len(kept_group)} removed={len(removed_group)}")
print(f"  candidate classes: {len(candidates)}")
print(f"  retained because still referenced: {len(reachable)}")
print(f"  removed as unreachable: {len(removed)}")
for descriptor in removed[:80]:
    print(f"  REMOVED {descriptor}")
if len(removed) > 80:
    print(f"  ... and {len(removed) - 80} more")
print("Legacy ad SDK cleanup completed; shared/referenced classes were retained.")
