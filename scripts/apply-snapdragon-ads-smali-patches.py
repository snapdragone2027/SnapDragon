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

def replace_in_method(relative_path: str, signature: str, old: str, new: str) -> None:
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
    method = source[start:end]
    if method.count(old) != 1:
        raise SystemExit(
            f"Expected exactly one anchor in {signature!r} of {relative_path}, found {method.count(old)}"
        )
    updated = method.replace(old, new, 1)
    # Ensure injected v-registers exist even when the original method had fewer locals.
    locals_match = re.search(r"(?m)^    \.locals (\d+)\s*$", updated)
    if locals_match:
        used = [int(value) for value in re.findall(r"\bv(\d+)\b", updated)]
        required = max(used, default=-1) + 1
        current = int(locals_match.group(1))
        if required > current:
            updated = updated[:locals_match.start(1)] + str(required) + updated[locals_match.end(1):]
    path.write_text(source[:start] + updated + source[end:], encoding="utf-8")
    print(f"PATCHED {relative_path}: {signature}")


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

# Disable remaining app-owned mediation dispatchers discovered by the
# post-patch call-site audit. These are real request/load entry points.
for relative_path, signature in (
    ("smali_classes2/o/cw6.smali", ".method public static final c(Lnet/pubnative/mediation/request/NormalAdRequestParams;Lo/cw6;Landroid/content/Context;Lnet/pubnative/mediation/request/CommonAdListener;)V"),
    ("smali_classes2/o/pv6.smali", ".method public requestAd(Landroid/content/Context;Lnet/pubnative/mediation/request/NormalAdRequestParams;Lnet/pubnative/mediation/request/CommonAdListener;)V"),
    ("smali_classes2/o/pv6.smali", ".method public requestBiddingAd(Landroid/content/Context;Lnet/pubnative/mediation/request/BiddingAdRequestParams;Lnet/pubnative/mediation/request/CommonAdListener;)V"),
    ("smali_classes2/o/r55.smali", ".method public e(Landroid/content/Context;JLjava/lang/String;Lnet/pubnative/mediation/request/CommonAdParams;Lnet/pubnative/mediation/request/CommonAdListener;)V"),
    ("smali_classes2/o/uv6.smali", ".method public static final c(Landroid/content/Context;Lnet/pubnative/mediation/request/NormalAdRequestParams;Lo/uv6;Lnet/pubnative/mediation/request/CommonAdListener;)V"),
    ("smali_classes2/o/v55.smali", ".method public e(Landroid/content/Context;JLjava/lang/String;Lnet/pubnative/mediation/request/CommonAdParams;Lnet/pubnative/mediation/request/CommonAdListener;)V"),
    ("smali_classes2/o/y55.smali", ".method public e(Landroid/content/Context;JLjava/lang/String;Lnet/pubnative/mediation/request/CommonAdParams;Lnet/pubnative/mediation/request/CommonAdListener;)V"),
    ("smali_classes2/o/zv6.smali", ".method public static final c(Landroid/content/Context;Lnet/pubnative/mediation/request/NormalAdRequestParams;Lnet/pubnative/mediation/request/CommonAdListener;)V"),
    ("smali_classes2/o/zv6.smali", ".method public static final d(Landroid/content/Context;Lnet/pubnative/mediation/request/BiddingAdRequestParams;Lnet/pubnative/mediation/request/CommonAdListener;)V"),
):
    no_op(relative_path, signature)

# Old PubNative beacon callbacks are not used by SnapDragon's own impression
# and click endpoints. Disable that legacy reporting bridge.
no_op(
    "smali_classes4/com/snaptube/ads/selfbuild/request/model/SnaptubeAdModel.smali",
    ".method public confirmBeacons(Ljava/lang/String;Landroid/content/Context;Landroid/view/View;Ljava/util/Map;)V",
)

# Keep the original SplashAdView load/state/analytics lifecycle intact. Inject
# the first-party campaign at the original SHOW_SPLASH transition, using the
# exact placement alias selected by the app rather than replacing S1() wholesale.
def find_class_file(descriptor: str) -> str:
    relative = descriptor.strip("L;") + ".smali"
    matches = sorted(root.glob("smali*/" + relative))
    if len(matches) != 1:
        raise SystemExit(f"Expected one Smali class {descriptor}, found {len(matches)}")
    return matches[0].relative_to(root).as_posix()


# Redirect every legacy native AdView at its shared load boundary. This
# covers mixed-list/search/feed placements that do not pass through the
# browser, YouTube detail, or My Files screen-specific call sites below.
# setPlacementAlias() remains owned by the original app; this method reads
# that exact alias and renders the Admin campaign into the same AdView host.
legacy_ad_view = find_class_file("Lcom/snaptube/ads/nativead/AdView;")
replace_method(
    legacy_ad_view,
    ".method public n0()V",
    """.method public n0()V
    .locals 2
    invoke-virtual {p0}, Landroid/view/View;->getContext()Landroid/content/Context;
    move-result-object v0
    invoke-virtual {p0}, Lcom/snaptube/ads/nativead/AdView;->getPlacementAlias()Ljava/lang/String;
    move-result-object v1
    invoke-static {v0, p0, v1}, Lcom/snapdragon/customer/ads/SnapDragonAds;->loadLegacyAdView(Landroid/content/Context;Ljava/lang/Object;Ljava/lang/String;)V
    return-void
.end method""",
)

# Preserve CleanSplashAdActivity and SplashAdActivity lifecycle. The S1() view
# entry point above now displays the first-party splash_launch campaign.
splash_activity = find_class_file("Lcom/snaptube/ads/activity/SplashAdActivity;")
clean_activity = find_class_file("Lcom/snaptube/premium/activity/CleanSplashAdActivity;")
explore_activity = find_class_file("Lcom/snaptube/premium/activity/ExploreActivity;")
listener = find_class_file("Lcom/snaptube/premium/files/downloaded/DownloadedTaskFragment$downloadingTaskListener$1;")
switch_map = find_class_file("Lcom/snaptube/premium/files/downloaded/DownloadedTaskFragment$downloadingTaskListener$1$a;")
# My Files uses the shared AdView.n0() boundary patched above. Keep its original
# O(Lo/j75;)V call intact: p1 is a j75 model object, not a placement String.

# Keep the mf3 source snapshots tied to the exact classes being patched.
repo_root = Path(__file__).resolve().parent.parent
snapshots = (
    ("CleanSplashAdActivity.smali", "Lcom/snaptube/premium/activity/CleanSplashAdActivity;"),
    ("SplashAdActivity.smali", "Lcom/snaptube/ads/activity/SplashAdActivity;"),
    ("DownloadedTaskFragment$downloadingTaskListener$1.smali",
     "Lcom/snaptube/premium/files/downloaded/DownloadedTaskFragment$downloadingTaskListener$1;"),
)
for snapshot, descriptor in snapshots:
    snapshot_path = repo_root / snapshot
    if not snapshot_path.is_file() or descriptor not in snapshot_path.read_text(encoding="utf-8"):
        raise SystemExit(f"Missing or mismatched mf3 source snapshot: {snapshot}")

for required in (clean_activity, splash_activity, explore_activity, listener, switch_map):
    if not (root / required).is_file():
        raise SystemExit(f"Required Smali file is missing: {required}")

# Playback fragment methods are intentionally left byte-for-byte intact until their
# original lifecycle bodies and safe insertion anchors are source-verified. Do not
# replace H4()/J4() wholesale: those methods may initialize playback/detail UI.

# Preserve ExploreActivity's original one-shot start-download bookkeeping and
# show the first-party campaign at the same guarded transition.
explore_activity_path = find_class_file("Lcom/snaptube/premium/activity/ExploreActivity;")
replace_in_method(
    explore_activity_path,
    ".method public final e2()V",
    "    iput-boolean v0, p0, Lcom/snaptube/premium/activity/ExploreActivity;->z:Z",
    """    iput-boolean v0, p0, Lcom/snaptube/premium/activity/ExploreActivity;->z:Z
    const-string v1, "START_DOWNLOAD_INTERSTITIAL"
    invoke-static {p0, v1}, Lcom/snapdragon/customer/ads/SnapDragonAds;->showInterstitial(Landroid/app/Activity;Ljava/lang/String;)V""",
)

# The YouTube detail-tab's original J4() creates and configures the top-banner
# AdView, then calls its SDK loader. Preserve that entire lifecycle and route only
# the final load into the same AdView host with the original placement ID.
ytb_detail_tab = find_class_file("Lcom/snaptube/premium/youtube/YtbVideoDetailTabFragment;")
replace_in_method(
    ytb_detail_tab,
    ".method public final J4()V",
    "    invoke-virtual {v0}, Lcom/snaptube/ads/nativead/AdView;->n0()V",
    """    invoke-virtual {v0}, Landroid/view/View;->getContext()Landroid/content/Context;
    move-result-object v4
    const-string v5, "NATIVE_YOUTUBE_DETAILS_TOP_BANNER"
    invoke-static {v4, v0, v5}, Lcom/snapdragon/customer/ads/SnapDragonAds;->loadLegacyAdView(Landroid/content/Context;Ljava/lang/Object;Ljava/lang/String;)V""",
)

# Re-enable the original ad-player host lifecycle but route its video content
# through SnapDragon campaigns. C0() is the actual SDK VAST/IMA player startup.
ad_player_container = find_class_file("Lcom/snaptube/ads/view/AdPlayerContainer;")
replace_method(
    ad_player_container,
    ".method public final C0()V",
    """.method public final C0()V
    .locals 2
    invoke-virtual {p0}, Landroid/view/View;->getContext()Landroid/content/Context;
    move-result-object v0
    iget-object v1, p0, Lcom/snaptube/ads/view/AdPlayerContainer;->a:Ljava/lang/String;
    invoke-static {v0, p0, v1}, Lcom/snapdragon/customer/ads/SnapDragonAds;->loadVideoAd(Landroid/content/Context;Landroid/view/ViewGroup;Ljava/lang/String;)V
    return-void
.end method""",
)
replace_method(
    ad_player_container,
    ".method public onAttachedToWindow()V",
    """.method public onAttachedToWindow()V
    .locals 0
    invoke-super {p0}, Landroid/widget/FrameLayout;->onAttachedToWindow()V
    invoke-direct {p0}, Lcom/snaptube/ads/view/AdPlayerContainer;->f0()V
    invoke-virtual {p0}, Lcom/snaptube/ads/view/AdPlayerContainer;->E0()V
    invoke-virtual {p0}, Lcom/snaptube/ads/view/AdPlayerContainer;->C0()V
    return-void
.end method""",
)

# Interstitial only in the verified FINISH switch branch (case 2). Require a live,
# resumed Fragment/Activity. SnapDragonAds also enforces an atomic 3-minute placement cooldown.
listener_signature = ".method public i(Lcom/snaptube/taskManager/datasets/TaskInfo;)V"
replace_in_method(listener, listener_signature, "    .locals 9", "    .locals 12")
finish_guard = """:cond_3
    iget-object v9, p0, Lcom/snaptube/premium/files/downloaded/DownloadedTaskFragment$downloadingTaskListener$1;->b:Lcom/snaptube/premium/files/downloaded/DownloadedTaskFragment;
    if-eqz v9, :snapdragon_finish_ad_done
    invoke-virtual {v9}, Landroidx/fragment/app/Fragment;->isAdded()Z
    move-result v10
    if-eqz v10, :snapdragon_finish_ad_done
    invoke-virtual {v9}, Landroidx/fragment/app/Fragment;->isResumed()Z
    move-result v10
    if-eqz v10, :snapdragon_finish_ad_done
    invoke-virtual {v9}, Landroidx/fragment/app/Fragment;->getActivity()Landroidx/fragment/app/FragmentActivity;
    move-result-object v10
    if-eqz v10, :snapdragon_finish_ad_done
    invoke-virtual {v10}, Landroid/app/Activity;->isFinishing()Z
    move-result v11
    if-nez v11, :snapdragon_finish_ad_done
    invoke-virtual {v10}, Landroid/app/Activity;->isDestroyed()Z
    move-result v11
    if-nez v11, :snapdragon_finish_ad_done
    const-string v11, "download_complete"
    invoke-static {v10, v11}, Lcom/snapdragon/customer/ads/SnapDragonAds;->showInterstitial(Landroid/app/Activity;Ljava/lang/String;)V

    :snapdragon_finish_ad_done"""
finish_anchor = ":cond_3\n    iget-boolean v0, p1, Lcom/snaptube/taskManager/datasets/TaskInfo;->p0:Z"
finish_replacement = finish_guard + "\n    iget-boolean v0, p1, Lcom/snaptube/taskManager/datasets/TaskInfo;->p0:Z"
replace_in_method(listener, listener_signature, finish_anchor, finish_replacement)


# Preserve VideoWebViewFragment's original visibility, RxBus and lifecycle
# setup. Render SnapDragon into the exact AdView host and reveal its parent;
# the first-party renderer hides the host on no-fill.
replace_in_method(
    "smali_classes4/com/snaptube/premium/fragment/VideoWebViewFragment.smali",
    ".method public final d5(Landroid/view/View;Z)V",
    """    invoke-virtual {p1, v0}, Lcom/snaptube/ads/nativead/AdView;->setShowCtaAction(Z)V""",
    """    invoke-virtual {p1, v0}, Lcom/snaptube/ads/nativead/AdView;->setShowCtaAction(Z)V
    iget-object v1, p0, Lcom/snaptube/premium/fragment/VideoWebViewFragment;->d0:Landroid/view/ViewGroup;
    const/4 v2, 0x0
    invoke-virtual {v1, v2}, Landroid/view/View;->setVisibility(I)V
    iget-object v1, p0, Lcom/snaptube/premium/fragment/VideoWebViewFragment;->c0:Lcom/snaptube/ads/nativead/AdView;
    invoke-virtual {v1}, Landroid/view/View;->getContext()Landroid/content/Context;
    move-result-object v2
    const-string v3, "NATIVE_BROWSER_BANNER"
    invoke-static {v2, v1, v3}, Lcom/snapdragon/customer/ads/SnapDragonAds;->loadLegacyAdView(Landroid/content/Context;Ljava/lang/Object;Ljava/lang/String;)V""",
)

# The browser reattaches its AdView when the WebView URL changes. Preserve
# that original URL/visibility logic, but keep the reattached slot first-party.
replace_in_method(
    "smali_classes4/com/snaptube/premium/fragment/VideoWebViewFragment.smali",
    ".method public final t5()V",
    "    invoke-virtual {v0}, Lcom/snaptube/ads/nativead/AdView;->n0()V",
    """    invoke-virtual {v0}, Landroid/view/View;->getContext()Landroid/content/Context;
    move-result-object v4
    const-string v5, "browser_banner"
    invoke-static {v4, v0, v5}, Lcom/snapdragon/customer/ads/SnapDragonAds;->loadLegacyAdView(Landroid/content/Context;Ljava/lang/Object;Ljava/lang/String;)V""",
)

# Preserve SplashAdView's state machine and original load bookkeeping, then
# attach the first-party interstitial to its actual load transition.
splash_view = find_class_file("Lcom/snaptube/ads/view/SplashAdView;")
replace_in_method(
    splash_view,
    ".method public final S1()V",
    """    invoke-virtual {p0, v0}, Lcom/snaptube/ads/view/SplashAdView;->C2(Lcom/snaptube/ads/view/SplashAdView$State;)V""",
    """    invoke-virtual {p0, v0}, Lcom/snaptube/ads/view/SplashAdView;->C2(Lcom/snaptube/ads/view/SplashAdView$State;)V
    invoke-virtual {p0}, Landroid/view/View;->getContext()Landroid/content/Context;
    move-result-object v8
    instance-of v9, v8, Landroid/app/Activity;
    if-eqz v9, :snapdragon_splash_campaign_done
    check-cast v8, Landroid/app/Activity;
    iget-object v9, p0, Lcom/snaptube/ads/view/SplashAdView;->f1:Ljava/lang/String;
    invoke-static {v8, v9}, Lcom/snapdragon/customer/ads/SnapDragonAds;->showInterstitial(Landroid/app/Activity;Ljava/lang/String;)V
    :snapdragon_splash_campaign_done""",
)


# The legacy choose-format reward callback sits directly in the download path.
# This placement is not part of the agreed 17-slot Admin catalog, so do not show an
# ad or call the retired provider here. Invoke the existing callback immediately with
# a null reward result so the native download continuation is never held waiting.
choose_format_binder = find_class_file(
    "Lcom/snaptube/plugin/extension/nonlifecycle/ad/ChooseFormatAdRewardViewBinder;"
)
replace_in_method(
    choose_format_binder,
    ".method public static final q(Lcom/snaptube/plugin/extension/nonlifecycle/ad/ChooseFormatAdRewardViewBinder;Landroid/content/Context;Lo/fp5;Landroid/view/View;Lcom/snaptube/plugin/extension/ins/view/DownloadButton$Status;)Lo/kib;",
    "    invoke-virtual {p3, p1, p2, p4, v0}, Lcom/snaptube/plugin/extension/nonlifecycle/ad/ChooseFormatAdRewardViewModel;->m(Landroid/content/Context;Lo/fp5;Lcom/snaptube/plugin/extension/ins/view/DownloadButton$Status;Lo/b94;)V",
    """    const-string v1, ""
    invoke-static {p1, v1, v0}, Lcom/snapdragon/customer/ads/SnapDragonAds;->showRewarded(Landroid/content/Context;Ljava/lang/String;Ljava/lang/Object;)V""",
)

print("SnapDragon legacy mediation/splash-load/browser patches applied.")
