#!/usr/bin/env python3
"""Keep SnapDragon on the current YouTube adapter API regardless of release version."""
from pathlib import Path
import re
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: patch-youtube-adapter-version-compat.py DECODED_DIR")

root = Path(sys.argv[1])
candidates = sorted(root.glob("smali*/com/snaptube/dataadapter/plugin/YouTubeDataAdapterProxy$Factory.smali"))
if len(candidates) != 1:
    raise SystemExit(
        "YouTubeDataAdapterProxy.Factory location check failed: expected exactly one "
        f"class, found {len(candidates)}: " + ", ".join(map(str, candidates))
    )

target = candidates[0]
source = target.read_text(encoding="utf-8")

# Namespace migration deliberately changes class descriptors before this patch,
# while preserving physical Smali paths. Do not pin this check to one obfuscated
# dependency signature: validate the unique public static factory entry instead.
factory_methods = re.findall(r"(?m)^\\.method public static create\\([^\\n]*$", source)
if len(factory_methods) != 1:
    raise SystemExit(
        "Expected exactly one public static YouTube adapter factory method; "
        f"found {len(factory_methods)}"
    )

marker = "    invoke-static {v6}, Lo/asa;->c(Landroid/content/Context;)I\\n\\n    .line 93"
if source.count(marker) != 1:
    if 'const-string v8, "com.snapdragon.customer"' in source:
        raise SystemExit("SnapDragon adapter compatibility guard already exists; refusing duplicate patch")
    raise SystemExit("Expected versionCode lookup anchor was not found exactly once")

# The namespace pass has already rewritten these app-owned interface descriptors.
for required in (
    "Lcom/snapdragon/dataadapter/IYouTubeDataAdapterCompat;",
    "Lcom/snapdragon/dataadapter/IYouTubeDataAdapter;",
):
    if required not in source:
        raise SystemExit("Adapter factory structure changed unexpectedly; missing " + required)

if ":cond_1" not in source:
    raise SystemExit("Expected modern-adapter branch label :cond_1 was not found")

replacement = (
    "    invoke-static {v6}, Lo/asa;->c(Landroid/content/Context;)I\\n\\n"
    "    # SnapDragon always consumes IYouTubeDataAdapter; its release versionCode is independent\\n"
    "    # of the legacy SnapTube API compatibility threshold.\\n"
    "    invoke-virtual {v6}, Landroid/content/Context;->getPackageName()Ljava/lang/String;\\n"
    "    move-result-object v7\\n"
    "    const-string v8, \\"com.snapdragon.customer\\"\\n"
    "    invoke-virtual {v8, v7}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z\\n"
    "    move-result v7\\n"
    "    if-nez v7, :cond_1\\n\\n"
    "    .line 93"
)

updated = source.replace(marker, replacement, 1)
if updated.count('const-string v8, "com.snapdragon.customer"') != 1:
    raise SystemExit("SnapDragon package guard verification failed")
if updated.count("if-nez v7, :cond_1") != 1:
    raise SystemExit("SnapDragon modern-adapter branch verification failed")
if updated.count("invoke-static {v6}, Lo/asa;->c(Landroid/content/Context;)I") != 1:
    raise SystemExit("Version-code lookup was unexpectedly duplicated")

target.write_text(updated, encoding="utf-8")
print(
    "SnapDragon package is pinned to the modern IYouTubeDataAdapter branch; "
    "legacy package compatibility remains unchanged."
)
