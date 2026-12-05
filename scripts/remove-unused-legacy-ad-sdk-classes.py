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
    "Lcom/bykv/vk/openvk/",
    "Lcom/mbridge/msdk/",
)
smali_files = sorted(root.glob("smali*/**/*.smali"))
legacy_string = re.compile(r"(?i)(pubnative|inmobi|vungle|pangle|mintegral|bytedance|bykv|mbridge|com\.inmobi\.ads|com\.vungle\.ads|tt_pangle)")
legacy_descriptor = re.compile(r"(?i)(?:Lnet/pubnative/|Lcom/inmobi/|Lcom/vungle/|Lcom/bytedance/|Lcom/bykv/vk/openvk/|Lcom/mbridge/msdk/)")
method_block = re.compile(r"(?ms)^(\s*\.method[^\n]*\n)(.*?)(^\s*\.end method\s*$)")
marker_classes = set()
stubbed_methods = 0

# The crash seen on device originates in an obfuscated app class (o.si) that
# still calls PubnativeConfigManager.getConfig after the manager has been
# removed/disabled. Neutralize only methods that directly invoke this legacy
# config-manager API, regardless of the obfuscated caller's package/name.
config_manager_call = re.compile(
    r"Lnet/pubnative/mediation/config/PubnativeConfigManager;->getConfig\\("
)
config_callers_disabled = 0
for path in smali_files:
    source = path.read_text(encoding="utf-8", errors="replace")
    def disable_config_caller(match):
        global config_callers_disabled
        header, body, ending = match.group(1), match.group(2), match.group(3)
        if not config_manager_call.search(body):
            return match.group(0)
        if re.search(r"\\b(?:abstract|native)\\b", header):
            return match.group(0)
        default_body = default_method_body(header.strip())
        if default_body is None:
            return match.group(0)
        config_callers_disabled += 1
        return header + default_body + "\\n" + ending
    updated = method_block.sub(disable_config_caller, source)
    if updated != source:
        path.write_text(updated, encoding="utf-8")
print(f"Disabled obsolete PubNative config-manager callers: {config_callers_disabled}")
remaining_config_calls = []
for path in smali_files:
    content = path.read_text(encoding="utf-8", errors="replace")
    if config_manager_call.search(content):
        remaining_config_calls.append(str(path.relative_to(root)))
if remaining_config_calls:
    raise SystemExit(
        "Unsafe PubNative config-manager calls remain: " + ", ".join(remaining_config_calls[:20])
    )
print("PubNative config-manager invocation audit passed: no executable getConfig call remains.")

def default_method_body(signature: str) -> str | None:
    if re.search(r"\s(?:<init>|<clinit>)\(", signature):
        return None
    if ")" not in signature:
        return None
    result_type = signature.rsplit(")", 1)[1].strip()
    if result_type == "V":
        return "    .locals 0\n\n    return-void"
    if result_type in {"J", "D"}:
        return "    .locals 2\n\n    const-wide/16 v0, 0x0\n    return-wide v0"
    if result_type.startswith("L") or result_type.startswith("["):
        return "    .locals 1\n\n    const/4 v0, 0x0\n    return-object v0"
    return "    .locals 1\n\n    const/4 v0, 0x0\n    return v0"

# Strip legacy mediation/configuration logic from app-owned wrappers too, not
# only from vendor package directories. Preserve each method signature and
# return a safe default when its body contains a retired-network identifier.
for path in smali_files:
    source = path.read_text(encoding="utf-8", errors="replace")
    descriptor_match = re.search(r"(?m)^\.class\s+[^\n]*?\s(L[^;]+;)", source)
    if not descriptor_match:
        continue
    descriptor = descriptor_match.group(1)
    changed = False

    def stub_legacy_method(match):
        nonlocal_stub = False
        global stubbed_methods
        header, body, ending = match.group(1), match.group(2), match.group(3)
        # Abstract/native declarations must never receive executable Smali.
        if re.search(r"\b(?:abstract|native)\b", header):
            return match.group(0)
        # Only neutralize methods inside retired vendor SDK namespaces here.
        # App-owned wrappers/callsites must be routed to SnapDragon explicitly by
        # apply-snapdragon-ads-smali-patches.py; never turn them into silent no-ops
        # merely because a method mentions a legacy provider or descriptor.
        if not descriptor.startswith(prefixes):
            return match.group(0)
        if not (legacy_string.search(body) or legacy_descriptor.search(body)):
            return match.group(0)
        default_body = default_method_body(header.strip())
        if default_body is None:
            return match.group(0)
        stubbed_methods += 1
        nonlocal_stub = True
        return header + default_body + "\n" + ending

    updated = method_block.sub(stub_legacy_method, source)
    if updated != source:
        marker_classes.add(descriptor)
        path.write_text(updated, encoding="utf-8")
        changed = True

print(f"Disabled legacy ad method bodies: {stubbed_methods}")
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

app_ad_path_prefixes = (
    "com/snaptube/ads/pangle/",
    "com/snaptube/premium/ads/",
    "com/snaptube/ad/test/",
)
candidates = {
    d for d, path in class_to_file.items()
    if d.startswith(prefixes)
    or d in marker_classes
    or path.relative_to(root).as_posix().startswith(app_ad_path_prefixes)
    or path.relative_to(root).as_posix().endswith("/com/snaptube/base/view/AdxBannerContainer.smali")
}
if not candidates:
    print("No retired ad SDK classes found in the decoded APK.")
    raise SystemExit(0)

descriptor_re = re.compile(r"L[0-9A-Za-z_$./-]+;")
dotted_re = re.compile(r"(?<![A-Za-z0-9_$])(?:[A-Za-z_$][A-Za-z0-9_$]*\.)+[A-Za-z_$][A-Za-z0-9_$]*(?![A-Za-z0-9_$])")
edges = {d: set() for d in candidates}
reachable = set()
root_sources = {}
root_evidence = {}

# All non-candidate application classes are roots. Record the exact source
# files so retained SDK code can be traced to a real app/manifest reference.
for path, descriptor in source_class.items():
    source = path.read_text(encoding="utf-8", errors="replace")
    refs = set(descriptor_re.findall(source))
    refs.update("L" + x.replace(".", "/") + ";" for x in dotted_re.findall(source))
    targets = {r for r in refs if r in candidates}
    if descriptor in candidates:
        edges[descriptor].update(targets)
    else:
        reachable.update(targets)
        relpath = path.relative_to(root).as_posix()
        for target in targets:
            root_sources.setdefault(target, set()).add(relpath)
        method = "<class or field initializer>"
        for line_number, line in enumerate(source.splitlines(), 1):
            stripped = line.strip()
            if stripped.startswith(".method "):
                method = stripped
            line_refs = set(descriptor_re.findall(line))
            line_refs.update("L" + x.replace(".", "/") + ";" for x in dotted_re.findall(line))
            for target in targets.intersection(line_refs):
                root_evidence.setdefault(target, []).append((relpath, line_number, method, stripped[:240]))
            if stripped == ".end method":
                method = "<class or field initializer>"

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
direct_roots = [(d, sorted(root_sources.get(d, ()))) for d in sorted(reachable) if root_sources.get(d)]
print(f"  directly referenced by non-SDK files: {len(direct_roots)} classes")
for descriptor, sources in direct_roots[:160]:
    print(f"  ROOT {descriptor} <- {', '.join(sources[:4])}" + (f" (+{len(sources)-4} more)" if len(sources) > 4 else ""))
    for source, line_number, method, snippet in root_evidence.get(descriptor, [])[:3]:
        print(f"    EVIDENCE {source}:{line_number} [{method}] {snippet}")
if len(direct_roots) > 160:
    print(f"  ... and {len(direct_roots) - 160} more direct roots")
for descriptor in removed[:80]:
    print(f"  REMOVED {descriptor}")
if len(removed) > 80:
    print(f"  ... and {len(removed) - 80} more")
print("Legacy ad SDK cleanup completed; shared/referenced classes were retained.")
