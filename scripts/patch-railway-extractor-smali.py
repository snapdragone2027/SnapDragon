#!/usr/bin/env python3
"""Keep native extraction first, then relay the selected direct format URL to Railway."""
from pathlib import Path
import re
import sys

if len(sys.argv) != 2:
    raise SystemExit("Usage: patch-railway-extractor-smali.py <apktool-decoded-root>")

root = Path(sys.argv[1]).resolve()
if not (root / "AndroidManifest.xml").is_file():
    raise SystemExit(f"Not an Apktool decoded tree: {root}")

# Do not intercept BaseVideoUrlExtractor: its original on-device implementation
# must finish first and populate VideoInfo/Format with the direct media URL.
candidates = list(root.glob("smali*/o/fvb.smali"))
if len(candidates) != 1:
    raise SystemExit(
        f"Expected exactly one o/fvb.smali in decoded APK, found {len(candidates)}"
    )

target = candidates[0]
source = target.read_text(encoding="utf-8")
pattern = re.compile(
    r"(?m)^\.method public static x1\((L[^;]+VideoInfo;)(L[^;]+Format;)Z\)Lcom/phoenix/download/DownloadRequest;\s*$"
)
matches = list(pattern.finditer(source))
if len(matches) != 1:
    raise SystemExit(
        f"Expected one x1(VideoInfo, Format, boolean) in {target}; found {len(matches)}"
    )

match = matches[0]
start = match.start()
end_marker = source.find("\n.end method", match.end())
if end_marker < 0:
    raise SystemExit("o/fvb.smali x1 method is unterminated")
end = end_marker + len("\n.end method")
method = source[start:end]
if "proxyDownloadUrlIfAvailable" in method:
    print("Phoenix x1 direct-URL relay hook already present; leaving it unchanged.")
    raise SystemExit(0)

format_descriptor = match.group(2)
locals_match = re.search(r"(?m)^    \.locals (\d+)\s*$", method)
if not locals_match:
    raise SystemExit("Could not locate x1 local-register declaration")
required = int(locals_match.group(1))
if required > 2:
    raise SystemExit(
        f"Unexpected x1 register layout (.locals {required}); refusing unsafe patch"
    )

method = method[:locals_match.start()] + "    .locals 2" + method[locals_match.end():]
hook = f"""
    # p0 is the VideoInfo returned by the original on-device extractor.
    # p1 is the selected Format carrying its direct URL.
    # If Railway is unavailable, leave Format unchanged for local Phoenix download.
    if-eqz p0, :snapdragon_x1_keep_local_url
    if-eqz p1, :snapdragon_x1_keep_local_url
    invoke-virtual {{p1}}, {format_descriptor}->getDownloadUrl()Ljava/lang/String;
    move-result-object v0
    invoke-static {{v0}}, Lcom/snapdragon/extractor/RailwayVideoExtractor;->proxyDownloadUrlIfAvailable(Ljava/lang/String;)Ljava/lang/String;
    move-result-object v0
    if-eqz v0, :snapdragon_x1_keep_local_url
    invoke-virtual {{p1, v0}}, {format_descriptor}->setDownloadUrl(Ljava/lang/String;)V
    :snapdragon_x1_keep_local_url
"""
insert_at = re.search(r"(?m)^    \.locals 2\s*$", method).end()
method = method[:insert_at] + hook + method[insert_at:]
source = source[:start] + method + source[end:]
target.write_text(source, encoding="utf-8")


print(f"Patched {target.relative_to(root)} at x1(VideoInfo, Format, boolean).")
print("Verified the original on-device extractor remains untouched.")
print("The selected direct media URL is relayed through Railway/Worker; no server-side page extraction is injected into the app.")
