#!/usr/bin/env python3
"""Apply exact, source-verified SnapDragon ad Smali patches to an Apktool tree."""
from pathlib import Path
import re
import sys

if len(sys.argv) != 2:
    raise SystemExit("Usage: apply-snapdragon-ads-smali-patches.py <apktool-decoded-root>")

root = Path(sys.argv[1]).resolve()
if not (root / "AndroidManifest.xml").is_file():
    raise SystemExit(f"Not an Apktool decoded tree: {root}")

def replace_method(relative_path: str, signature: str, replacement: str) -> None:
    path = root / relative_path
    if not path.is_file():
        raise SystemExit(f"Required Smali file is missing: {relative_path}")
    source = path.read_text(encoding="utf-8")
    matches = list(re.finditer(r"(?m)^" + re.escape(signature) + r"\s*$", source))
    if len(matches) != 1:
        raise SystemExit(
            f"Expected exactly one {signature!r} in {relative_path}, found {len(matches)}"
        )
    start = matches[0].start()
    end_marker = source.find("\n.end method", matches[0].end())
    if end_marker < 0:
        raise SystemExit(f"Missing .end method for {signature!r} in {relative_path}")
    end = end_marker + len("\n.end method")
    new_source = source[:start] + replacement.rstrip() + source[end:]
    path.write_text(new_source, encoding="utf-8")
    print(f"PATCHED {relative_path}: {signature}")

def no_op(relative_path: str, signature: str) -> None:
    replace_method(relative_path, signature, signature + "\n    .locals 0\n\n    return-void\n.end method")

# Stop Pangle mediation entry points before they create or load Pangle ad objects.
pangle = "smali_classes2/com/bytedance/sdk/openadsdk/adapter/PangleMediationAdapter.smali"
for signature in (
    ".method public loadAppOpenAd(Lcom/bytedance/sdk/openadsdk/mediation/adapter/appopenad/PAGMAppOpenAdConfiguration;Lcom/bytedance/sdk/openadsdk/mediation/adapter/PAGMAdLoadCallback;)V",
    ".method public loadBannerAd(Lcom/bytedance/sdk/openadsdk/mediation/adapter/banner/PAGMBannerAdConfiguration;Lcom/bytedance/sdk/openadsdk/mediation/adapter/PAGMAdLoadCallback;)V",
    ".method public loadInterstitialAd(Lcom/bytedance/sdk/openadsdk/mediation/adapter/interstitial/PAGMInterstitialAdConfiguration;Lcom/bytedance/sdk/openadsdk/mediation/adapter/PAGMAdLoadCallback;)V",
    ".method public loadNativeAd(Lcom/bytedance/sdk/openadsdk/mediation/adapter/feed/PAGMNativeAdConfiguration;Lcom/bytedance/sdk/openadsdk/mediation/adapter/PAGMAdLoadCallback;)V",
    ".method public loadRewardAd(Lcom/bytedance/sdk/openadsdk/mediation/adapter/reward/PAGMRewardAdConfiguration;Lcom/bytedance/sdk/openadsdk/mediation/adapter/PAGMAdLoadCallback;)V",
):
    no_op(pangle, signature)

# Stop each PubNative mediation request entry point before coroutine/manager dispatch.
for relative_path in (
    "smali_classes5/net/pubnative/mediation/adapter/network/InmobiBaseNetworkAdapter.smali",
    "smali_classes5/net/pubnative/mediation/adapter/network/MintegralBaseNetworkAdapter.smali",
    "smali_classes5/net/pubnative/mediation/adapter/network/VungleBaseAdapter.smali",
):
    no_op(relative_path, ".method public request(Landroid/content/Context;)V")

# The splash view's S1() is the verified legacy loadAd entry point.
no_op(
    "smali_classes4/com/snaptube/ads/view/SplashAdView.smali",
    ".method public final S1()V",
)

# Replace the browser's exact legacy-banner setup with a first-party independent banner host.
browser_method = r""".method public final d5(Landroid/view/View;Z)V
    .locals 4

    const v0, 0x7f090092
    invoke-virtual {p1, v0}, Landroid/view/View;->findViewById(I)Landroid/view/View;
    move-result-object v0
    check-cast v0, Landroid/view/ViewGroup;
    iput-object v0, p0, Lcom/snaptube/premium/fragment/VideoWebViewFragment;->d0:Landroid/view/ViewGroup;

    const v0, 0x7f0900b7
    invoke-virtual {p1, v0}, Landroid/view/View;->findViewById(I)Landroid/view/View;
    move-result-object v0
    check-cast v0, Lcom/snaptube/ads/nativead/AdView;
    iput-object v0, p0, Lcom/snaptube/premium/fragment/VideoWebViewFragment;->c0:Lcom/snaptube/ads/nativead/AdView;

    iget-object v1, p0, Lcom/snaptube/premium/fragment/VideoWebViewFragment;->d0:Landroid/view/ViewGroup;
    if-eqz v1, :cond_disable

    invoke-static {}, Lcom/snaptube/premium/app/PhoenixApplication;->C()Lcom/snaptube/premium/app/PhoenixApplication;
    move-result-object v0
    invoke-virtual {v0}, Lcom/snaptube/premium/app/PhoenixApplication;->n()Z
    move-result v0
    if-eqz v0, :cond_disable

    sget-object v0, Lo/gq0;->a:Lo/gq0;
    invoke-virtual {v0}, Lo/gq0;->b()Z
    move-result v0
    if-eqz v0, :cond_disable

    if-eqz p2, :cond_disable

    const/4 v0, 0x1
    iput-boolean v0, p0, Lcom/snaptube/premium/fragment/VideoWebViewFragment;->b0:Z
    const/4 v0, 0x0
    invoke-virtual {v1, v0}, Landroid/view/View;->setVisibility(I)V

    # Remove the legacy AdView before the root is attached, preventing its old loader from starting.
    iget-object v0, p0, Lcom/snaptube/premium/fragment/VideoWebViewFragment;->c0:Lcom/snaptube/ads/nativead/AdView;
    if-eqz v0, :cond_load_snapdragon
    const/16 v2, 0x8
    invoke-virtual {v0, v2}, Landroid/view/View;->setVisibility(I)V
    invoke-virtual {v0}, Landroid/view/View;->getParent()Landroid/view/ViewParent;
    move-result-object v2
    instance-of v3, v2, Landroid/view/ViewGroup;
    if-eqz v3, :cond_load_snapdragon
    check-cast v2, Landroid/view/ViewGroup;
    invoke-virtual {v2, v0}, Landroid/view/ViewGroup;->removeView(Landroid/view/View;)V

    :cond_load_snapdragon
    invoke-virtual {p0}, Landroidx/fragment/app/Fragment;->getContext()Landroid/content/Context;
    move-result-object v0
    if-eqz v0, :cond_return
    iget-object v1, p0, Lcom/snaptube/premium/fragment/VideoWebViewFragment;->d0:Landroid/view/ViewGroup;
    const-string v2, "browser_banner"
    invoke-static {v0, v1, v2}, Lcom/snapdragon/customer/ads/SnapDragonAds;->loadBanner(Landroid/content/Context;Landroid/view/ViewGroup;Ljava/lang/String;)V
    goto :cond_return

    :cond_disable
    const/4 v0, 0x0
    iput-boolean v0, p0, Lcom/snaptube/premium/fragment/VideoWebViewFragment;->b0:Z
    iget-object v1, p0, Lcom/snaptube/premium/fragment/VideoWebViewFragment;->d0:Landroid/view/ViewGroup;
    if-eqz v1, :cond_hide_legacy
    const/16 v0, 0x8
    invoke-virtual {v1, v0}, Landroid/view/View;->setVisibility(I)V

    :cond_hide_legacy
    iget-object v0, p0, Lcom/snaptube/premium/fragment/VideoWebViewFragment;->c0:Lcom/snaptube/ads/nativead/AdView;
    if-eqz v0, :cond_return
    const/16 v1, 0x8
    invoke-virtual {v0, v1}, Landroid/view/View;->setVisibility(I)V
    invoke-virtual {v0}, Landroid/view/View;->getParent()Landroid/view/ViewParent;
    move-result-object v1
    instance-of v2, v1, Landroid/view/ViewGroup;
    if-eqz v2, :cond_return
    check-cast v1, Landroid/view/ViewGroup;
    invoke-virtual {v1, v0}, Landroid/view/ViewGroup;->removeView(Landroid/view/View;)V

    :cond_return
    return-void
.end method"""
replace_method(
    "smali_classes4/com/snaptube/premium/fragment/VideoWebViewFragment.smali",
    ".method public final d5(Landroid/view/View;Z)V",
    browser_method,
)
print("SnapDragon legacy mediation/splash-load/browser patches applied.")
