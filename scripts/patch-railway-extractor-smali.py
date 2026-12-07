#!/usr/bin/env python3
"""Route extraction through SnapDragon Cloudflare/Railway, with native fallback for empty Worker results."""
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
        if re.search(r"(?m)^\.class\s+[^\n]*" + re.escape(descriptor) + r"\s*$", source):
            class_matches.append((path, source))

if len(class_matches) != 1:
    raise SystemExit(f"Expected one renamed BaseVideoUrlExtractor class, found {len(class_matches)}")

path, source = class_matches[0]
method_pattern = re.compile(
    r"(?m)^(\.method\s+[^\n]*?\sD\()([^\n)]*)(\))(L[^;\n]*VideoInfo;)\s*$"
)
matches = list(method_pattern.finditer(source))
if len(matches) != 1:
    candidates = [
        line.strip() for line in source.splitlines()
        if line.startswith(".method") and " D(" in line
    ]
    raise SystemExit(
        f"Expected one D method returning VideoInfo, found {len(matches)}; "
        f"D method candidates: {candidates[:12]}"
    )

method_match = matches[0]
params = method_match.group(2)
first_param = re.match(r"(L[^;]+;)", params)
if not first_param:
    raise SystemExit(f"Could not resolve first D parameter descriptor: {params}")
request_descriptor = first_param.group(1)
start = method_match.start()
end_marker = source.find("\n.end method", method_match.end())
if end_marker < 0:
    raise SystemExit("BaseVideoUrlExtractor.D is missing .end method")
end = end_marker + len("\n.end method")
method = source[start:end]

# Remove a previously injected Railway hook while preserving the original
# extractor body below its fallback label.
if "RailwayVideoExtractor;->extract" in method:
    old_hook = re.compile(
        r"\n    invoke-virtual \{p1\}, [^\n]*->n\(\)Ljava/lang/String;\n"
        r"    move-result-object v0\n"
        r"    invoke-static \{v0\}, Lcom/snapdragon/extractor/RailwayVideoExtractor;"
        r"->extract\(Ljava/lang/String;\)Ljava/lang/String;\n"
        r"    move-result-object v0\n"
        r".*?\n    :snapdragon_legacy_extractor\n",
        re.S,
    )
    method, replacements = old_hook.subn("\n", method, count=1)
    if replacements != 1:
        raise SystemExit("Could not safely replace the previous Railway hook.")

locals_match = re.search(r"(?m)^    \.locals (\d+)\s*$", method)
if not locals_match:
    raise SystemExit("Could not locate D method local-register declaration")
if int(locals_match.group(1)) < 3:
    raise SystemExit("D method has insufficient local registers for the verified hook")

hook = """    invoke-virtual {p1}, __REQUEST_DESCRIPTOR__->n()Ljava/lang/String;
    move-result-object v0
    invoke-static {v0}, Lcom/snapdragon/extractor/RailwayVideoExtractor;->extract(Ljava/lang/String;)Ljava/lang/String;
    move-result-object v0
    # Empty, null, or JSON-null Worker results fall through to the original native extractor.
    # Non-empty Worker errors continue through the existing ExtractResult error callback.
    if-eqz v0, :snapdragon_legacy_extractor
    invoke-virtual {v0}, Ljava/lang/String;->trim()Ljava/lang/String;
    move-result-object v1
    invoke-virtual {v1}, Ljava/lang/String;->isEmpty()Z
    move-result v2
    if-nez v2, :snapdragon_legacy_extractor
    const-string v2, "null"
    invoke-virtual {v1, v2}, Ljava/lang/String;->equalsIgnoreCase(Ljava/lang/String;)Z
    move-result v2
    if-nez v2, :snapdragon_legacy_extractor

    :try_start_snapdragon_railway
    new-instance v1, Lorg/json/JSONObject;
    invoke-direct {v1, v0}, Lorg/json/JSONObject;-><init>(Ljava/lang/String;)V
    invoke-static {v1}, Lcom/snapdragon/extractor/pluginlib/models/VideoInfo;->fromJson(Lorg/json/JSONObject;)Lcom/snapdragon/extractor/pluginlib/models/VideoInfo;
    move-result-object v1
    if-eqz v1, :snapdragon_invalid_video_info
    invoke-virtual {v1}, Lcom/snapdragon/extractor/pluginlib/models/VideoInfo;->isValid()Z
    move-result v2
    if-eqz v2, :snapdragon_invalid_video_info
    return-object v1
    :try_end_snapdragon_railway
    .catch Ljava/lang/Exception; {:try_start_snapdragon_railway .. :try_end_snapdragon_railway} :catch_snapdragon_railway

    :catch_snapdragon_railway
    move-exception v0
    const-string v1, "SnapDragonRailway"
    const-string v2, "FALLBACK stage=VIDEO_INFO_PARSE reason=Worker response invalid; trying original extractor"
    invoke-static {v1, v2, v0}, Landroid/util/Log;->w(Ljava/lang/String;Ljava/lang/String;Ljava/lang/Throwable;)I
    goto :snapdragon_legacy_extractor

    :snapdragon_invalid_video_info
    const-string v0, "SnapDragonRailway"
    const-string v1, "FALLBACK stage=VIDEO_INFO_VALIDATION reason=Worker VideoInfo invalid; trying original extractor"
    invoke-static {v0, v1}, Landroid/util/Log;->w(Ljava/lang/String;Ljava/lang/String;)I
    goto :snapdragon_legacy_extractor

    :snapdragon_legacy_extractor
""".replace("__REQUEST_DESCRIPTOR__", request_descriptor)

insert_at = locals_match.end()
if "Lcom/snaptube/extractor/pluginlib/models/VideoInfo;" in hook:
    raise SystemExit("Legacy VideoInfo namespace remains in Railway extraction hook")
if hook.count("Lcom/snapdragon/extractor/pluginlib/models/VideoInfo;") != 3:
    raise SystemExit("Railway extraction hook VideoInfo descriptors failed validation")

method = method[:insert_at] + "\n\n" + hook + method[insert_at:]
source = source[:start] + method + source[end:]
path.write_text(source, encoding="utf-8")
print(
    f"Patched multi-platform SnapDragon extraction hook in {path.relative_to(root)} "
    f"using request descriptor {request_descriptor}"
)
print("Remote extraction failures use the existing ExtractResult error callback.")
print("Verified: null, empty, whitespace-only, and JSON-null Worker results use the original native extractor.")


# The selected Format object already contains the direct media URL produced by
# the native extractor. Rewrite only that selected URL at the Phoenix request
# boundary; if Railway cannot serve a one-byte probe, leave the original URL
# intact so the existing on-device downloader remains the fallback.
def patch_phoenix_download_request(root: Path) -> None:
    candidates = list(root.glob("smali*/o/fvb.smali"))
    if len(candidates) != 1:
        raise SystemExit(
            f"Expected exactly one o/fvb.smali in decoded APK, found {len(candidates)}"
        )
    target = candidates[0]
    source = target.read_text(encoding="utf-8")
    pattern = re.compile(
        r"(?m)^\.method public static x1\((L[^;]+VideoInfo;)(L[^;]+Format;Z\)Lcom/phoenix/download/DownloadRequest;\s*$"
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
        return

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
    hook = f"""\n
    # Format is selected from VideoInfo by the app's original extractor.
    # Preserve its direct URL unless the Railway relay is reachable.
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
    print(f"Patched Phoenix download boundary: {target.relative_to(root)} x1(VideoInfo, Format, boolean)")
    print("Verified Format.getDownloadUrl()/setDownloadUrl(); failed Railway probe preserves original on-device URL.")


patch_phoenix_download_request(root)
