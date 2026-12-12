#!/usr/bin/env python3
"""Keep SnapDragon on the current YouTube adapter API regardless of release version."""
from pathlib import Path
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
method = ".method public static create(Lo/io7;Lcom/snaptube/dataadapter/youtube/SessionStore;)Lcom/snaptube/dataadapter/IBaseYouTubeDataAdapter;"
if source.count(method) != 1:
    raise SystemExit("Expected exactly one YouTubeDataAdapterProxy.Factory.create method")
marker = "    invoke-static {v6}, Lo/asa;->c(Landroid/content/Context;)I\n\n    .line 93"
if source.count(marker) != 1:
    if "com.snapdragon.customer" in source:
        raise SystemExit("SnapDragon adapter compatibility guard already exists; refusing duplicate patch")
    raise SystemExit("Expected versionCode lookup anchor was not found exactly once")
replacement = (
    "    invoke-static {v6}, Lo/asa;->c(Landroid/content/Context;)I\n\n"
    "    # SnapDragon always consumes IYouTubeDataAdapter; its release versionCode is independent\n"
    "    # of the legacy SnapTube API compatibility threshold.\n"
    "    invoke-virtual {v6}, Landroid/content/Context;->getPackageName()Ljava/lang/String;\n"
    "    move-result-object v7\n"
    "    const-string v8, \"com.snapdragon.customer\"\n"
    "    invoke-virtual {v8, v7}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z\n"
    "    move-result v7\n"
    "    if-nez v7, :cond_1\n\n"
    "    .line 93"
)
updated = source.replace(marker, replacement, 1)
if updated.count('const-string v8, "com.snapdragon.customer"') != 1:
    raise SystemExit("SnapDragon package guard verification failed")
if updated.count("if-nez v7, :cond_1") != 1:
    raise SystemExit("SnapDragon modern-adapter branch verification failed")
for required in (
    "Lcom/snaptube/dataadapter/IYouTubeDataAdapterCompat;",
    "Lcom/snaptube/dataadapter/IYouTubeDataAdapter;",
    "check-cast p0, Lcom/snaptube/dataadapter/IYouTubeDataAdapter;",
):
    if required not in updated:
        raise SystemExit("Adapter factory structure changed unexpectedly; missing " + required)
target.write_text(updated, encoding="utf-8")
print("SnapDragon package is pinned to the modern IYouTubeDataAdapter branch; legacy package compatibility remains unchanged.")
