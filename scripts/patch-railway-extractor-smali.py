#!/usr/bin/env python3
"""Route YouTube extraction through the SnapDragon Cloudflare/Railway proxy."""
from pathlib import Path
import re
import sys

if len(sys.argv) != 2:
    raise SystemExit("Usage: patch-railway-extractor-smali.py <apktool-decoded-root>")

root = Path(sys.argv[1]).resolve()
if not (root / "AndroidManifest.xml").is_file():
    raise SystemExit(f"Not an Apktool decoded tree: {root}")

descriptor = "Lcom/snapdragon/customer/extractor/BaseVideoUrlExtractor;"
class_matches = []
for tree in root.glob("smali*"):
    for path in tree.rglob("*.smali"):
        source = path.read_text(encoding="utf-8")
        if re.search(r"(?m)^\\.class\\s+[^\\n]*" + re.escape(descriptor) + r"\\s*$", source):
            class_matches.append((path, source))

if len(class_matches) != 1:
    raise SystemExit(f"Expected one renamed BaseVideoUrlExtractor class, found {len(class_matches)}")

path, source = class_matches[0]
signature = ".method public D(Lcom/snapdragon/customer/extractor/a;Lo/av4;)Lcom/snaptube/extractor/pluginlib/models/VideoInfo;"
matches = list(re.finditer(r"(?m)^" + re.escape(signature) + r"\\s*$", source))
if len(matches) != 1:
    raise SystemExit(f"Expected one YouTube extraction method D(...), found {len(matches)}")

start = matches[0].start()
end_marker = source.find("\\n.end method", matches[0].end())
if end_marker < 0:
    raise SystemExit("BaseVideoUrlExtractor.D is missing .end method")
end = end_marker + len("\\n.end method")
method = source[start:end]

if "RailwayVideoExtractor;->extract" in method:
    print("SnapDragon Railway extraction hook already present; leaving it unchanged.")
    raise SystemExit(0)

locals_match = re.search(r"(?m)^    \\.locals (\\d+)\\s*$", method)
if not locals_match:
    raise SystemExit("Could not locate D method local-register declaration")
if int(locals_match.group(1)) < 3:
    raise SystemExit("D method has insufficient local registers for the verified hook")

hook = """    invoke-virtual {p1}, Lcom/snapdragon/customer/extractor/a;->n()Ljava/lang/String;
    move-result-object v0
    invoke-static {v0}, Lcom/snapdragon/extractor/RailwayVideoExtractor;->extract(Ljava/lang/String;)Ljava/lang/String;
    move-result-object v0
    if-eqz v0, :snapdragon_legacy_extractor

    :try_start_snapdragon_railway
    new-instance v1, Lorg/json/JSONObject;
    invoke-direct {v1, v0}, Lorg/json/JSONObject;-><init>(Ljava/lang/String;)V
    invoke-static {v1}, Lcom/snaptube/extractor/pluginlib/models/VideoInfo;->fromJson(Lorg/json/JSONObject;)Lcom/snaptube/extractor/pluginlib/models/VideoInfo;
    move-result-object v1
    if-eqz v1, :snapdragon_legacy_extractor
    invoke-virtual {v1}, Lcom/snaptube/extractor/pluginlib/models/VideoInfo;->isValid()Z
    move-result v2
    if-eqz v2, :snapdragon_legacy_extractor
    return-object v1
    :try_end_snapdragon_railway
    .catch Ljava/lang/Exception; {:try_start_snapdragon_railway .. :try_end_snapdragon_railway} :catch_snapdragon_railway
    :catch_snapdragon_railway
    move-exception v0
    :snapdragon_legacy_extractor
"""

insert_at = locals_match.end()
method = method[:insert_at] + "\\n\\n" + hook + method[insert_at:]
path.write_text(source[:start] + method + source[end:], encoding="utf-8")
print(f"Patched YouTube extraction hook in {path.relative_to(root)}")
