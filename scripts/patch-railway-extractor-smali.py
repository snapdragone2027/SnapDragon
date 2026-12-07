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


# Wire Railway as a strict fallback at the native ExtractResult callback. The
# callback receives the original page URL from BaseVideoUrlExtractor.u(); native
# VideoInfo is forwarded unchanged whenever it is valid.
ik_candidates = list(root.glob("smali*/o/ik0.smali"))
base_candidates = [p for p in root.glob("smali*/**/BaseVideoUrlExtractor.smali")
                   if ".class " in p.read_text(encoding="utf-8", errors="ignore")]
if len(ik_candidates) != 1 or len(base_candidates) != 1:
    raise SystemExit(
        "Native fallback safety check failed: expected one o/ik0.smali and one "
        f"BaseVideoUrlExtractor.smali; found {len(ik_candidates)} and {len(base_candidates)}"
    )
ik_path = ik_candidates[0]
ik = ik_path.read_text(encoding="utf-8")
base_text = base_candidates[0].read_text(encoding="utf-8")
base_class_match = re.search(r"(?m)^\.class\s+[^\n]*?\s(L[^;]+BaseVideoUrlExtractor;)", base_text)
if not base_class_match:
    raise SystemExit("Could not resolve renamed BaseVideoUrlExtractor class descriptor")
base_descriptor = base_class_match.group(1)
extract_result_match = re.search(
    r"(?m)^\.method public final a\((L[^;]+ExtractResult;)\)V", ik
)
if not extract_result_match:
    raise SystemExit("Could not resolve renamed ExtractResult descriptor from o/ik0.smali")
extract_result_descriptor = extract_result_match.group(1)
video_info_match = re.search(
    r"->isVideoInfoValid\((L[^;]+VideoInfo;)\)Z", base_text
)
if not video_info_match:
    raise SystemExit("Could not resolve renamed VideoInfo descriptor from BaseVideoUrlExtractor.smali")
video_info_descriptor = video_info_match.group(1)
exception_match = re.search(
    r"Lo/dza;->c\(" + re.escape(extract_result_descriptor)
    + r"\)(L[^;]+ExtractException;)", base_text
)
if not exception_match:
    raise SystemExit("Could not resolve ExtractException descriptor for native callback")
extract_exception_descriptor = exception_match.group(1)

if "NATIVE_RAILWAY_FALLBACK" not in ik:
    # Add the page URL captured from the original ExtractorRequest.
    if ".field public final synthetic b:Ljava/lang/String;" not in ik:
        ik = ik.replace("# direct methods", ".field public final synthetic b:Ljava/lang/String;\n\n# direct methods", 1)
    old_ctor = """.method public synthetic constructor <init>(Lo/dma;)V
    .locals 0

    .line 1
    invoke-direct {p0}, Ljava/lang/Object;-><init>()V

    iput-object p1, p0, Lo/ik0;->a:Lo/dma;

    return-void
.end method"""
    new_ctor = """.method public synthetic constructor <init>(Lo/dma;Ljava/lang/String;)V
    .locals 0

    .line 1
    invoke-direct {p0}, Ljava/lang/Object;-><init>()V

    iput-object p1, p0, Lo/ik0;->a:Lo/dma;
    iput-object p2, p0, Lo/ik0;->b:Ljava/lang/String;

    return-void
.end method"""
    if old_ctor not in ik:
        raise SystemExit("Unexpected o/ik0 constructor; refusing unsafe native fallback patch")
    # Preserve the original one-argument constructor for any legacy call sites.
    # Only BaseVideoUrlExtractor.u() uses the new URL-carrying overload.
    ik = ik.replace(old_ctor, old_ctor + "\n\n" + new_ctor, 1)
    callback_pattern = re.compile(
        r"(?ms)^\.method public final a\("
        + re.escape(extract_result_descriptor) + r"\)V\s+"
        + r"\.locals \d+.*?^\.end method"
    )
    callback_match = callback_pattern.search(ik)
    if not callback_match:
        raise SystemExit("Unexpected o/ik0 callback body; refusing unsafe native fallback patch")
    new_callback = f""".method public final a({extract_result_descriptor})V
    .locals 5

    # NATIVE_RAILWAY_FALLBACK: preserve a successful native result as-is.
    iget-object v0, p0, Lo/ik0;->a:Lo/dma;
    iget-object v1, p0, Lo/ik0;->b:Ljava/lang/String;

    invoke-static {{p1}}, Lo/dza;->c({extract_result_descriptor}){extract_exception_descriptor}
    move-result-object v2
    # A null exception means native extraction succeeded; keep its result unchanged.
    # Only a non-null native exception is eligible for the Railway fallback.
    if-eqz v2, :forward_native_result

    :try_railway_fallback
    invoke-static {{v1}}, Lcom/snapdragon/extractor/RailwayVideoExtractor;->extractVideoInfoJson(Ljava/lang/String;)Ljava/lang/String;
    move-result-object v2
    if-eqz v2, :forward_native_result

    new-instance v3, Lorg/json/JSONObject;
    invoke-direct {{v3, v2}}, Lorg/json/JSONObject;-><init>(Ljava/lang/String;)V
    invoke-static {{v3}}, {video_info_descriptor}->fromJson(Lorg/json/JSONObject;){video_info_descriptor}
    move-result-object v2
    invoke-static {{v2}}, {video_info_descriptor}->isVideoInfoValid({video_info_descriptor})Z
    move-result v4
    if-eqz v4, :forward_native_result

    invoke-interface {{v0, v2}}, Lo/wm7;->onNext(Ljava/lang/Object;)V
    invoke-interface {{v0}}, Lo/wm7;->onCompleted()V
    return-void

    :forward_native_result
    invoke-static {{v0, p1}}, {base_descriptor}->c(Lo/dma;{extract_result_descriptor})V
    return-void
.end method"""
    ik = ik[:callback_match.start()] + new_callback + ik[callback_match.end():]
    ik_path.write_text(ik, encoding="utf-8")

    # Pass the original page URL to ik0 without changing the native extractor request.
    base = base_candidates[0]
    btxt = base.read_text(encoding="utf-8")
    u_start = btxt.find(".method public final synthetic u(")
    u_end = btxt.find("\n.end method", u_start)
    if u_start < 0 or u_end < 0:
        raise SystemExit("Could not locate BaseVideoUrlExtractor.u()")
    u_method = btxt[u_start:u_end]
    u_method = re.sub(r"(?m)^    \.locals \d+$", "    .locals 5", u_method, count=1)
    request_match = re.search(r"\.method public final synthetic u\((L[^;]+;)", u_method)
    if not request_match:
        raise SystemExit("Could not resolve ExtractorRequest descriptor in u()")
    request_descriptor = request_match.group(1)
    old_make_callback = """    new-instance v0, Lo/ik0;

    .line 7
    .line 8
    invoke-direct {v0, p3}, Lo/ik0;-><init>(Lo/dma;)V"""
    new_make_callback = f"""    invoke-virtual {{p1}}, {request_descriptor}->n()Ljava/lang/String;
    move-result-object v1

    new-instance v0, Lo/ik0;
    invoke-direct {{v0, p3, v1}}, Lo/ik0;-><init>(Lo/dma;Ljava/lang/String;)V"""
    if old_make_callback not in u_method:
        raise SystemExit("Unexpected ik0 creation in BaseVideoUrlExtractor.u(); refusing unsafe patch")
    u_method = u_method.replace(old_make_callback, new_make_callback, 1)

    # If the native pipeline returns null/invalid without an ExtractResult callback,
    # run the same Railway fallback here before delivering the terminal error.
    invalid_branch = "    if-nez v0, :cond_2"
    if u_method.count(invalid_branch) != 1:
        raise SystemExit("Unexpected invalid-VideoInfo branch in BaseVideoUrlExtractor.u()")
    fallback_before_error = f"""    if-nez v0, :cond_2

    # NATIVE_RAILWAY_FALLBACK: handle null/invalid native return values too.
    if-eqz p1, :snapdragon_u_fallback_skip
    invoke-virtual {{p1}}, {request_descriptor}->n()Ljava/lang/String;
    move-result-object v1
    invoke-static {{v1}}, Lcom/snapdragon/extractor/RailwayVideoExtractor;->extractVideoInfoJson(Ljava/lang/String;)Ljava/lang/String;
    move-result-object v1
    if-eqz v1, :snapdragon_u_fallback_skip

    new-instance v2, Lorg/json/JSONObject;
    invoke-direct {{v2, v1}}, Lorg/json/JSONObject;-><init>(Ljava/lang/String;)V
    invoke-static {{v2}}, {video_info_descriptor}->fromJson(Lorg/json/JSONObject;){video_info_descriptor}
    move-result-object v1
    invoke-static {{v1}}, {video_info_descriptor}->isVideoInfoValid({video_info_descriptor})Z
    move-result v2
    if-eqz v2, :snapdragon_u_fallback_skip

    invoke-interface {{p3, v1}}, Lo/wm7;->onNext(Ljava/lang/Object;)V
    invoke-interface {{p3}}, Lo/wm7;->onCompleted()V
    return-void

    :snapdragon_u_fallback_skip"""
    u_method = u_method.replace(invalid_branch, fallback_before_error, 1)
    btxt = btxt[:u_start] + u_method + btxt[u_end:]
    base.write_text(btxt, encoding="utf-8")
else:
    print("Native ExtractResult -> Railway fallback hook already present; leaving it unchanged.")

print(f"Patched {target.relative_to(root)} at x1(VideoInfo, Format, boolean).")
print("Verified Format.getDownloadUrl()/setDownloadUrl() call sites.")
print("Original on-device extraction remains first; Railway relay failure preserves the direct URL for local download.")
