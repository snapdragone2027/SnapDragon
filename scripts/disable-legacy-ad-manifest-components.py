#!/usr/bin/env python3
"""Disable legacy ad-only manifest entry points while retaining SnapDragon ad hosts."""
from pathlib import Path
import re
import sys

if len(sys.argv) != 2:
    raise SystemExit("Usage: disable-legacy-ad-manifest-components.py <apktool-decoded-root>")

root = Path(sys.argv[1]).resolve()
manifest = root / "AndroidManifest.xml"
if not manifest.is_file():
    raise SystemExit(f"Missing AndroidManifest.xml: {manifest}")

# Keep SplashAdActivity and CleanSplashAdActivity: their existing view lifecycle
# is reused as the host for SnapDragon Admin campaigns. All other entries below
# belong to retired vendor renderers, tracking, redirect, or ad-keeper paths.
disabled_components = (
    "com.snaptube.ads.selfbuild.AdRedirectService",
    "com.snaptube.ads.AdsBrowser",
    "com.snaptube.ads.feedback.newui.AdFeedbackActivity",
    "com.snaptube.ads.mraid.AdsHybridActivity",
    "com.snaptube.ads.selfbuild.request.verify.StaticAppInstalledReceiver",
    "com.snaptube.ads.infomobi.receiver.ReceiverDelegate",
    "com.snaptube.ads.infomobi.receiver.InitReceiver",
    "com.snaptube.ads.daemon.RebirthJobService",
    "com.snaptube.ads.keeper.StubService",
    "com.snaptube.ads.keeper.StubReceiver",
    "com.snaptube.ads.keeper.KeeperService",
    "com.snaptube.ads.keeper.KeeperReceiver",
    "com.snaptube.premium.activity.CleanAdRedirectActivity",
    "com.inmobi.ads.rendering.InMobiAdActivity",
    "com.inmobi.ads.rendering.InMobiInAppBrowserActivity",
    "com.vungle.ads.internal.ui.VungleActivity",
    "com.bytedance.sdk.openadsdk.activity.TTLandingPageActivity",
    "com.bytedance.sdk.openadsdk.activity.TTPlayableLandingPageActivity",
    "com.bytedance.sdk.openadsdk.activity.TTVideoLandingPageLink2Activity",
    "com.bytedance.sdk.openadsdk.activity.TTDelegateActivity",
    "com.bytedance.sdk.openadsdk.activity.TTWebsiteActivity",
    "com.bytedance.sdk.openadsdk.activity.TTAppOpenAdActivity",
    "com.bytedance.sdk.openadsdk.activity.TTRewardVideoActivity",
    "com.bytedance.sdk.openadsdk.activity.TTRewardExpressVideoActivity",
    "com.bytedance.sdk.openadsdk.activity.TTFullScreenVideoActivity",
    "com.bytedance.sdk.openadsdk.activity.TTFullScreenExpressVideoActivity",
    "com.bytedance.sdk.openadsdk.activity.TTInterstitialActivity",
    "com.bytedance.sdk.openadsdk.activity.TTInterstitialExpressActivity",
    "com.bytedance.sdk.openadsdk.activity.TTAdActivity",
    "com.bytedance.sdk.openadsdk.multipro.aidl.BinderPoolService",
    "com.mbridge.msdk.reward.player.MBRewardVideoActivity",
    "com.mbridge.msdk.activity.MBCommonActivity",
    "com.mbridge.msdk.out.LoadingActivity",
)

text = manifest.read_text(encoding="utf-8")
tag_re = re.compile(r"<(?:activity|activity-alias|service|receiver|provider)\\b[^>]*>", re.S)
changed = []
for name in disabled_components:
    matches = []
    name_re = re.compile(r'android:name\\s*=\\s*"' + re.escape(name) + r'"')
    for match in tag_re.finditer(text):
        if name_re.search(match.group(0)):
            matches.append(match)
    if len(matches) != 1:
        raise SystemExit(f"Expected exactly one manifest component {name}, found {len(matches)}")
    match = matches[0]
    tag = match.group(0)
    if re.search(r'android:enabled\\s*=\\s*"[^"]+"', tag):
        updated = re.sub(r'android:enabled\\s*=\\s*"[^"]+"', 'android:enabled="false"', tag, count=1)
    else:
        if tag.endswith("/>"):
            updated = tag[:-2] + ' android:enabled="false"/>'
        else:
            updated = tag[:-1] + ' android:enabled="false">'
    text = text[:match.start()] + updated + text[match.end():]
    changed.append(name)

# Remove the Pangle SDK version marker so no retired SDK auto-discovery path
# treats this APK as a configured Pangle application.
text, metadata_count = re.subn(
    r'<meta-data\\b(?=[^>]*android:name="com\\.bytedance\\.sdk\\.pangle\\.version")[^>]*/>',
    "",
    text,
    count=1,
)
if metadata_count != 1:
    raise SystemExit(f"Expected exactly one Pangle version metadata entry, found {metadata_count}")

for name in changed:
    if not re.search(
        r'<(?:activity|activity-alias|service|receiver|provider)\\b(?=[^>]*android:name="' + re.escape(name) + r'")(?=[^>]*android:enabled="false")[^>]*>',
        text,
        re.S,
    ):
        raise SystemExit(f"Legacy ad component was not disabled: {name}")

manifest.write_text(text, encoding="utf-8")
print(f"Disabled {len(changed)} retired ad/keeper manifest components.")
print("Removed the Pangle SDK version metadata marker.")
print("Preserved SplashAdActivity and CleanSplashAdActivity for first-party campaign hosts.")
