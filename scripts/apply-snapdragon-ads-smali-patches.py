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

# The splash view's S1() is the verified legacy loadAd entry point.
no_op(
    "smali_classes4/com/snaptube/ads/view/SplashAdView.smali",
    ".method public final S1()V",
)

# Skip only the registered CleanSplashAdActivity subclass. BaseActivity.onCreate
# still runs, but SplashAdActivity's ad setup and splash timer are bypassed.
def find_class_file(descriptor: str) -> str:
    relative = descriptor.strip("L;") + ".smali"
    matches = sorted(root.glob("smali*/" + relative))
    if len(matches) != 1:
        raise SystemExit(f"Expected one Smali class {descriptor}, found {len(matches)}")
    return matches[0].relative_to(root).as_posix()

splash_activity = find_class_file("Lcom/snaptube/ads/activity/SplashAdActivity;")
clean_activity = find_class_file("Lcom/snaptube/premium/activity/CleanSplashAdActivity;")
explore_activity = find_class_file("Lcom/snaptube/premium/activity/ExploreActivity;")
listener = find_class_file("Lcom/snaptube/premium/files/downloaded/DownloadedTaskFragment$downloadingTaskListener$1;")
switch_map = find_class_file("Lcom/snaptube/premium/files/downloaded/DownloadedTaskFragment$downloadingTaskListener$1$a;")
myfiles_ad_holder = find_class_file("Lcom/snaptube/premium/ads/AdOldListDelegate$AdViewHolder;")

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

# Keep the original My Files native-ad holder layout and placement margins, but
# replace only its legacy network loader with the first-party Admin campaign loader.
replace_in_method(
    myfiles_ad_holder,
    ".method public O(Lo/j75;)V",
    "    invoke-virtual {v0}, Lcom/snaptube/ads/nativead/AdView;->n0()V",
    """    invoke-virtual {v0}, Landroid/view/View;->getContext()Landroid/content/Context;
    move-result-object v1
    const-string v2, "my_files_banner"
    invoke-static {v1, v0, v2}, Lcom/snapdragon/customer/ads/SnapDragonAds;->loadBanner(Landroid/content/Context;Landroid/view/ViewGroup;Ljava/lang/String;)V""",
)

# Add the first-party download-start placement without replacing the original
# ExploreActivity.e2() body. Its original statements are part of the download flow
# and must remain intact; only one local register is added for the placement key.
def inject_at_method_start(relative_path: str, signature: str) -> None:
    path = root / relative_path
    source = path.read_text(encoding="utf-8")
    matches = list(re.finditer(r"(?m)^" + re.escape(signature) + r"\s*$", source))
    if len(matches) != 1:
        raise SystemExit(f"Expected exactly one {signature!r} in {relative_path}, found {len(matches)}")
    start = matches[0].start()
    end_marker = source.find("\n.end method", matches[0].end())
    if end_marker < 0:
        raise SystemExit(f"Missing .end method for {signature!r} in {relative_path}")
    method_end = end_marker + len("\n.end method")
    method = source[start:method_end]
    if "SnapDragonAds;->showInterstitial" in method and '"download_start"' in method:
        print(f"ALREADY PATCHED {relative_path}: {signature}")
        return
    locals_match = re.search(r"(?m)^    \.locals (\d+)\s*$", method)
    if not locals_match:
        raise SystemExit(f"Expected a .locals declaration in {signature!r} of {relative_path}")
    local_count = int(locals_match.group(1))
    updated = method[:locals_match.start(1)] + str(local_count + 1) + method[locals_match.end(1):]
    injection = (
        "\n\n    const-string v" + str(local_count) + ', "download_start"'
        + "\n    invoke-static {p0, v" + str(local_count) + "}, "
        + "Lcom/snapdragon/customer/ads/SnapDragonAds;->showInterstitial("
        + "Landroid/app/Activity;Ljava/lang/String;)V"
    )
    locals_end = re.search(r"(?m)^    \.locals \d+\s*$", updated).end()
    updated = updated[:locals_end] + injection + updated[locals_end:]
    path.write_text(source[:start] + updated + source[method_end:], encoding="utf-8")
    print(f"INJECTED {relative_path}: {signature} (original body preserved)")

inject_at_method_start(explore_activity, ".method public final e2()V")

manifest_text = (root / "AndroidManifest.xml").read_text(encoding="utf-8")
if "CleanSplashAdActivity" not in manifest_text or "ExploreActivity" not in manifest_text:
    raise SystemExit("Manifest does not declare the CleanSplash-to-Explore route")

clean_text = (root / clean_activity).read_text(encoding="utf-8")
if "CleanSplashAdActivity$a" in clean_text:
    find_class_file("Lcom/snaptube/premium/activity/CleanSplashAdActivity$a;")

# The supplied switch map was inspected: FINISH maps to case 2 in listener.i().
switch_text = (root / switch_map).read_text(encoding="utf-8")
finish_pos = switch_text.find("TaskStatus;->FINISH")
if finish_pos < 0 or not re.search(
    r"const/4\s+\w+,\s*0x2[\s\S]{0,120}?aput",
    switch_text[finish_pos:finish_pos + 320],
):
    raise SystemExit("TaskStatus.FINISH is not verified as switch-map case 2")

splash_signature = ".method public onCreate(Landroid/os/Bundle;)V"
base_on_create = "    invoke-super {p0, p1}, Lcom/snaptube/base/BaseActivity;->onCreate(Landroid/os/Bundle;)V"
splash_bypass = """    instance-of v0, p0, Lcom/snaptube/premium/activity/CleanSplashAdActivity;
    if-eqz v0, :snapdragon_continue_splash

    new-instance v0, Landroid/content/Intent;
    const-class v1, Lcom/snaptube/premium/activity/ExploreActivity;
    invoke-direct {v0, p0, v1}, Landroid/content/Intent;-><init>(Landroid/content/Context;Ljava/lang/Class;)V
    const v1, 0x24000000
    invoke-virtual {v0, v1}, Landroid/content/Intent;->addFlags(I)Landroid/content/Intent;
    invoke-virtual {p0, v0}, Landroid/app/Activity;->startActivity(Landroid/content/Intent;)V
    invoke-virtual {p0}, Landroid/app/Activity;->finish()V
    return-void

    :snapdragon_continue_splash"""
replace_in_method(splash_activity, splash_signature, base_on_create, base_on_create + "\n" + splash_bypass)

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

# Route the verified choose-format reward callback through the Admin video campaign.
# The existing binder callback is preserved: it resumes the original download flow
# after a completed reward, or fail-opens on no-fill/playback failure/dismissal.
choose_format_binder = find_class_file(
    "Lcom/snaptube/plugin/extension/nonlifecycle/ad/ChooseFormatAdRewardViewBinder;"
)
replace_in_method(
    choose_format_binder,
    ".method public static final q(Lcom/snaptube/plugin/extension/nonlifecycle/ad/ChooseFormatAdRewardViewBinder;Landroid/content/Context;Lo/fp5;Landroid/view/View;Lcom/snaptube/plugin/extension/ins/view/DownloadButton$Status;)Lo/kib;",
    "    invoke-virtual {p3, p1, p2, p4, v0}, Lcom/snaptube/plugin/extension/nonlifecycle/ad/ChooseFormatAdRewardViewModel;->m(Landroid/content/Context;Lo/fp5;Lcom/snaptube/plugin/extension/ins/view/DownloadButton$Status;Lo/b94;)V",
    """    const-string v1, "choose_format"
    invoke-static {p1, v1, v0}, Lcom/snapdragon/customer/ads/SnapDragonAds;->showRewarded(Landroid/content/Context;Ljava/lang/String;Ljava/lang/Object;)V""",
)

print("SnapDragon legacy mediation/splash-load/browser patches applied.")


# Diagnostic: expose the actual downloaded-tab fragment lifecycle and the legacy ad holder
# from the exact decoded APK so placement changes target the real visible container.
downloaded_fragment = find_class_file("Lcom/snaptube/premium/files/downloaded/DownloadedTaskFragment;")
for relative_path in (downloaded_fragment, myfiles_ad_holder):
    source = (root / relative_path).read_text(encoding="utf-8")
    print(f"=== SNAPDRAGON_AD_HOST_DIAGNOSTIC_BEGIN {relative_path} ===")
    for field in re.findall(r"(?m)^\\.field[^\\n]*", source):
        print(field)
    methods = re.findall(r"(?ms)^\\.method[^\\n]*\\n.*?^\\.end method", source)
    for method in methods:
        signature = method.splitlines()[0]
        if relative_path == downloaded_fragment or any(key in signature for key in (" O(", " onCreateView(", " onViewCreated(", "getView(")):
            print(method)
    print(f"=== SNAPDRAGON_AD_HOST_DIAGNOSTIC_END {relative_path} ===")
