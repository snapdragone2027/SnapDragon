#!/usr/bin/env python3
"""Audit app-owned call sites into retired ad SDKs after SnapDragon patches.

The APK may retain model classes for binary compatibility. Getters, constructors,
and analytics metadata accessors are reported separately; the build fails only
when app-owned code can invoke a retired vendor request/load/show/beacon API.
"""
from collections import Counter
from pathlib import Path
import re
import sys

if len(sys.argv) != 2:
    raise SystemExit("Usage: audit-legacy-ad-call-sites.py <apktool-decoded-root>")

root = Path(sys.argv[1]).resolve()
sdk_prefixes = (
    "Lnet/pubnative/", "Lcom/inmobi/", "Lcom/vungle/",
    "Lcom/bytedance/", "Lcom/bykv/vk/openvk/", "Lcom/mbridge/",
    "Lcom/mobvista/", "Lcom/mintegral/",
)
network_methods = {
    "load", "loadfrombid", "loadad", "loadappopenad", "loadbannerad",
    "loadinterstitialad", "loadnativead", "loadrewardad", "request",
    "requestad", "requestbiddingad", "requestads", "showad", "show",
    "loadbeacon", "loadads", "fetchad",
}
invoke_re = re.compile(r"^\s*invoke-[^ ]+\s+.*?(L[^;]+;)->([^ (]+)", re.I)
method_re = re.compile(r"(?ms)^\s*(\.method[^\n]*\n)(.*?)(^\s*\.end method\s*$)")
network_calls = []
model_calls = []
type_refs = []

for path in sorted(root.glob("smali*/**/*.smali")):
    relative = path.relative_to(root)
    parts = relative.parts
    if not parts or not parts[0].startswith("smali"):
        continue
    caller = "L" + "/".join(parts[1:])[:-len(".smali")] + ";"
    if caller.startswith(sdk_prefixes):
        continue
    source = path.read_text(encoding="utf-8", errors="replace")
    for match in method_re.finditer(source):
        header, body = match.group(1).strip(), match.group(2)
        for line_no, line in enumerate(body.splitlines(), 1):
            m = invoke_re.match(line)
            if m and m.group(1).startswith(sdk_prefixes):
                record = (relative, caller, header, line_no, line.strip())
                if m.group(2).lower() in network_methods:
                    network_calls.append(record)
                else:
                    model_calls.append(record)
            elif any(prefix in line for prefix in sdk_prefixes):
                type_refs.append((relative, caller, header, line_no, line.strip()))

for relative, caller, header, line_no, line in network_calls:
    print(f"APP_LEGACY_AD_NETWORK_CALL {relative} {caller} {header} body_line={line_no}: {line[:300]}")
print(f"SUMMARY app_legacy_network_calls={len(network_calls)} model_or_callback_calls={len(model_calls)} sdk_type_refs={len(type_refs)}")
if model_calls:
    counts = Counter(item[1] for item in model_calls)
    print("MODEL_CALLER_SUMMARY " + ", ".join(f"{name}:{count}" for name, count in counts.most_common(25)))
if type_refs:
    counts = Counter(item[1] for item in type_refs)
    print("SDK_TYPE_REFERENCE_CALLERS " + ", ".join(f"{name}:{count}" for name, count in counts.most_common(25)))
if network_calls:
    print("ERROR: retired ad SDK request/load/show/beacon calls remain in app-owned code.")
    raise SystemExit(2)
print("PASS: no app-owned request/load/show/beacon calls target retired ad SDKs.")

manifest_path = root / "AndroidManifest.xml"
if not manifest_path.is_file():
    raise SystemExit("FAIL: decoded AndroidManifest.xml is missing")
manifest = manifest_path.read_text(encoding="utf-8")
disabled_manifest_components = (
    "com.snapdragon.ads.selfbuild.AdRedirectService",
    "com.snapdragon.ads.AdsBrowser",
    "com.snapdragon.ads.feedback.newui.AdFeedbackActivity",
    "com.snapdragon.ads.mraid.AdsHybridActivity",
    "com.snapdragon.ads.selfbuild.request.verify.StaticAppInstalledReceiver",
    "com.snapdragon.ads.infomobi.receiver.ReceiverDelegate",
    "com.snapdragon.ads.infomobi.receiver.InitReceiver",
    "com.snapdragon.ads.daemon.RebirthJobService",
    "com.snapdragon.ads.keeper.StubService",
    "com.snapdragon.ads.keeper.StubReceiver",
    "com.snapdragon.ads.keeper.KeeperService",
    "com.snapdragon.ads.keeper.KeeperReceiver",
    "com.snapdragon.customer.activity.CleanAdRedirectActivity",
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
present_disabled = 0
for name in disabled_manifest_components:
    component_pattern = r'<(?:activity|activity-alias|service|receiver|provider)\b(?=[^>]*android:name="' + re.escape(name) + r'")[^>]*>'
    matches = list(re.finditer(component_pattern, manifest, re.S))
    if len(matches) > 1:
        raise SystemExit("FAIL: duplicate legacy ad manifest component: " + name)
    if not matches:
        continue
    if not re.search(r'android:enabled="false"', matches[0].group(0)):
        raise SystemExit("FAIL: legacy ad manifest component is still enabled: " + name)
    present_disabled += 1
legacy_splash_host = "com.snaptube.ads.activity.SplashAdActivity"
if re.search(r'<activity\b(?=[^>]*android:name="' + re.escape(legacy_splash_host) + r'")[^>]*>', manifest, re.S):
    raise SystemExit("FAIL: legacy SplashAdActivity namespace remains in the APK manifest")
splash_host = "com.snapdragon.ads.activity.SplashAdActivity"
splash_match = re.search(r'<activity\b(?=[^>]*android:name="' + re.escape(splash_host) + r'")[^>]*>', manifest, re.S)
if not splash_match:
    raise SystemExit("FAIL: first-party SplashAdActivity host is missing")
if re.search(r'android:enabled="false"', splash_match.group(0)):
    raise SystemExit("FAIL: first-party SplashAdActivity host was disabled")
if "com.bytedance.sdk.pangle.version" in manifest:
    raise SystemExit("FAIL: retired Pangle version metadata remains in manifest")
print(f"PASS: {present_disabled} present legacy ad/keeper manifest components disabled; first-party splash host preserved.")
