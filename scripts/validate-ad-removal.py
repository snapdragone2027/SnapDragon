#!/usr/bin/env python3
"""Guard the SnapDragon ad-removal build against download regressions."""
from pathlib import Path
import re
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: validate-ad-removal.py DECODED_APK_DIR")
root = Path(sys.argv[1]).resolve()
if not (root / "AndroidManifest.xml").is_file():
    raise SystemExit("FAIL: decoded AndroidManifest.xml is missing")

changed = [
    "smali_classes4/com/snaptube/premium/activity/ExploreActivity.smali",
    "smali_classes4/com/snaptube/premium/files/downloaded/DownloadedTaskViewModel.smali",
    "smali_classes4/com/snaptube/premium/activity/YtbVideoDetailsFragment.smali",
    "smali_classes4/com/snaptube/premium/activity/YtbPlaylistFragment.smali",
    "smali_classes5/com/snaptube/search/view/SearchYoutubeAllFragment.smali",
    "smali_classes5/com/snaptube/search/view/SearchVideoFragment.smali",
    "smali_classes4/com/snaptube/premium/playback/detail/VideoPlaybackFragment.smali",
    "smali_classes4/com/snaptube/premium/fragment/VideoWebViewFragment.smali",
    "smali_classes5/com/snaptube/premium/youtube/YtbVideoDetailTabFragment.smali",
    "smali_classes4/com/snaptube/ads/view/AdPlayerContainer.smali",
]
for rel in changed:
    path = root / rel
    if not path.is_file():
        raise SystemExit(f"FAIL: expected patched Smali file missing: {rel}")
    source = path.read_text(encoding="utf-8")
    if source.count(".method ") != source.count(".end method"):
        raise SystemExit(f"FAIL: unbalanced Smali methods: {rel}")

# The downloaded-list method now only refreshes no ad positions. The underlying
# list and download-task data sources remain untouched.
vm = (root / changed[1]).read_text(encoding="utf-8")
match = re.search(r"(?ms)^\.method public final Z0\(\)V\s*(.*?)^\.end method", vm)
if not match:
    raise SystemExit("FAIL: DownloadedTaskViewModel.Z0()V is missing")
body = match.group(1)
if "return-void" not in body or any(x in body for x in (
    "AdOldListDelegate", "Lcom/snaptube/premium/ads/a;", "Lo/e9;->g(",
    "Lcom/snaptube/premium/files/pojo/DownloadData;",
)):
    raise SystemExit("FAIL: downloaded-list ad injection is not fully disabled")

# Verify the ordinary download engine is still present and callable.
core = [
    "smali_classes3/com/phoenix/download/DownloadService.smali",
    "smali_classes3/com/phoenix/download/DownloadRequest.smali",
    "smali_classes3/com/phoenix/download/DownloadInfoSingle.smali",
]
for rel in core:
    path = root / rel
    if not path.is_file() or ".method " not in path.read_text(encoding="utf-8"):
        raise SystemExit(f"FAIL: ordinary download component missing: {rel}")

# Only the ad helper itself and its dedicated SDK player family may retain
# internal ad-placement helper invocations.
for path in root.glob("smali*/**/*.smali"):
    rel = path.relative_to(root).as_posix()
    if rel.endswith("/o/h9.smali") or "/AdPlayerContainer" in rel:
        continue
    source = path.read_text(encoding="utf-8", errors="ignore")
    if re.search(r"Lo/h9;->(?:h|i|j)\(", source):
        raise SystemExit(f"FAIL: active ad-placement helper call remains: {rel}")
    if "Lo/pd;->j(" in source:
        raise SystemExit(f"FAIL: active VAST/IMA ad-player call remains: {rel}")

# The former vendor ad service hosts must no longer be contacted.
domain_keys = (root / "smali_classes5/com/wandoujia/base/config/DomainKey.smali").read_text(encoding="utf-8")
for host in ("api.ad.snaptube.app", "callback.ad.snaptube.app", "api-event.falconnet.app", "config.ad.falconnet.app", "report.ad.snaptube.app"):
    if f'"{host}"' in domain_keys:
        raise SystemExit(f"FAIL: legacy ad endpoint remains active: {host}")
if domain_keys.count('"127.0.0.1"') < 5:
    raise SystemExit("FAIL: expected five disabled legacy ad endpoint hosts")

print("PASS: 10 patched Smali files have balanced methods")
print("PASS: five legacy vendor ad endpoints are disabled")
print("PASS: downloaded-list ad injection is disabled")
print("PASS: DownloadService, DownloadRequest, and DownloadInfoSingle are preserved")
print("PASS: no app ad-placement helper calls remain outside ad helpers")
