#!/usr/bin/env bash
set -euo pipefail
OUT=diagnostics
rm -rf "$OUT"
mkdir -p "$OUT"
apktool d base.apk -o "$OUT/original" -f
{
  echo "=== About activity and legacy updater inventory ==="
  find "$OUT/original" -path '*/com/snaptube/premium/user/activity/MeAboutActivity.smali' -print
  echo
  echo "=== Update method definitions and references ==="
  grep -RInE '(^\.method .*m1\(|->m1\(\)V|check_for_updates|about_update_up_to_date)' "$OUT/original"/smali* 2>/dev/null || true
  echo
  echo "=== Update resource references ==="
  grep -RInE 'check_for_updates|about_update_up_to_date|about_dialog_version' "$OUT/original"/res 2>/dev/null || true
  echo
  echo "=== Complete legacy updater reference map ==="
  grep -RInE 'CheckSelfUpgradeManager|UpgradeConfig|selfupgrade|NormalUpdateActivity|ForceUpdateActivity|BaseUpgradeActivity|InstallNewPackageActivity|CheckSelfUpgradeReceiver|L[o]/u;|Lo/u;|->f\(Lcom/snaptube/premium/selfupgrade' "$OUT/original"/smali* "$OUT/original"/AndroidManifest.xml "$OUT/original"/res 2>/dev/null || true
  echo
  echo "=== About activity update call graph ==="
  ABOUT=$(find "$OUT/original"/smali* -path '*/com/snaptube/premium/user/activity/MeAboutActivity.smali' -print -quit)
  if [ -n "$ABOUT" ]; then
    grep -nE '^\.method|CheckSelfUpgradeManager|UpgradeConfig|->m1\(|->c1\(|->Z0\(|->p1\(|GitHubUpdater|setOnClickListener|invoke-' "$ABOUT" || true
  fi
  echo
  echo "=== Download coordinator call sites ==="
  grep -RInF 'AppCoordinatorUtil;->s(' "$OUT/original"/smali* 2>/dev/null || true
  echo
  echo "=== Migration and install references ==="
  grep -RInE 'AppCoordinatorUtil|DOWNLOAD_CHOOSE_FORMAT|InstallNewPackageActivity|selfupgrade|market://' "$OUT/original"/smali* 2>/dev/null | head -n 1500 || true
  echo
  echo "=== Download task and format pipeline inventory ==="
  grep -RIlE 'DownloadTask|TaskManager|AppCoordinatorUtil|DOWNLOAD_CHOOSE_FORMAT|DownloadUrl|downloadUrl|download_url|video_to_audio|merge_output_format|yt-dlp|youtube\.com/watch' "$OUT/original"/smali* 2>/dev/null | sort -u || true
  echo
  echo "=== Download API, URL, and HTTP client references ==="
  grep -RInE 'https?://|/download|/extract|/api/media|/api/v1/tasks|okhttp3|retrofit2|HttpURLConnection|DownloadManager|RequestBody|ResponseBody' "$OUT/original"/smali* 2>/dev/null | grep -Ei 'download|extract|media|youtube|okhttp|retrofit|httpurlconnection|requestbody|responsebody|taskmanager|coordinator' | head -n 2500 || true
  echo
  echo "=== Download failure and completion handling ==="
  grep -RInE 'download_failed|download_fail|download_succeed|download_complete|download_completed|video_to_audio_failed|TaskStatus;->(ERROR|FINISH)|Media processing failed|Download failed' "$OUT/original"/smali* "$OUT/original"/res 2>/dev/null | head -n 1500 || true
} > "$OUT/REPORT.txt"
find "$OUT/original" -path '*/MeAboutActivity*.smali' -exec cp --parents {} "$OUT" \;
find "$OUT/original" -path '*/CheckSelfUpgradeManager*.smali' -exec cp --parents {} "$OUT" \;
find "$OUT/original" -path '*/UpgradeConfig*.smali' -exec cp --parents {} "$OUT" \;
find "$OUT/original" -path '*/selfupgrade/*.smali' -exec cp --parents {} "$OUT" \;
find "$OUT/original" -name 'gc6.smali' -exec cp --parents {} "$OUT" \;
find "$OUT/original" -path '*/AppCoordinatorUtil.smali' -exec cp --parents {} "$OUT" \;

# Preserve the exact application-side download state and completion handlers for review.
mkdir -p "$OUT/source"
for rel in \
  'com/snaptube/premium/files/downloaded/DownloadedTaskViewModel.smali' \
  'com/snaptube/premium/files/DownloadTaskRepository.smali' \
  'com/snaptube/premium/files/downloading/DownloadingTaskFragment.smali' \
  'com/snaptube/premium/files/downloaded/DownloadedTaskFragment$downloadingTaskListener$1.smali' \
  'com/snaptube/premium/dialog/DownloadAndSharePopupFragment.smali' \
  'com/snaptube/premium/fragment/VideoWebViewFragment.smali' \
  'com/snaptube/premium/utils/AppCoordinatorUtil.smali' \
  'com/snaptube/taskManager/datasets/TaskInfo.smali' \
  'o/tj7.smali' \
  'o/zua.smali'; do
  src=$(find "$OUT/original"/smali* -path "*/$rel" -print -quit)
  if [ -n "$src" ]; then cp --parents "$src" "$OUT/source"; fi
done
# Preserve the complete YouTube entry-point screens; these contain the actual
# format-selection and download-start wiring that must be traced before integration.
mkdir -p "$OUT/source/youtube-entry-points"
for rel in \
  'com/snaptube/plugin/extension/nonlifecycle/BaseSingleContentFragment.smali' \
  'com/snaptube/plugin/extension/nonlifecycle/youtube/YoutubeContentFragment.smali' \
  'com/snaptube/plugin/extension/nonlifecycle/youtube/YoutubeAllFormatFragment.smali'; do
  src=$(find "$OUT/original"/smali* -path "*/$rel" -print -quit)
  if [ -n "$src" ]; then
    cp --parents "$src" "$OUT/source/youtube-entry-points"
    echo "Preserved YouTube entry point: $src"
  else
    echo "WARNING: YouTube entry point not found: $rel"
  fi
done

# Build a focused inventory of classes involved in video metadata, format
# selection, extractor/network requests, and download dispatch. Keep complete
# source for the matched classes so call chains can be verified, not guessed.
{
  echo "=== Focused YouTube extraction / format / request class inventory ==="
  grep -RIlE 'youtube\.com/watch|youtubei/v1|googlevideo\.com|VideoInfo|videoInfo|VideoFormat|videoFormat|FormatList|formatList|extractor|Extractor|DownloadRequest|downloadRequest|DownloadUrl|downloadUrl|AppCoordinatorUtil;->s\(' "$OUT/original"/smali* --include='*.smali' 2>/dev/null | sort -u || true
} > "$OUT/YOUTUBE_EXTRACTION_CLASS_INVENTORY.txt"

mkdir -p "$OUT/source/youtube-extraction-candidates"
count=0
while IFS= read -r src; do
  [ -f "$src" ] || continue
  cp --parents "$src" "$OUT/source/youtube-extraction-candidates"
  count=$((count + 1))
done < <(grep -RIlE 'youtube\.com/watch|youtubei/v1|googlevideo\.com|VideoInfo|videoInfo|VideoFormat|videoFormat|FormatList|formatList|extractor|Extractor|DownloadRequest|downloadRequest|DownloadUrl|downloadUrl|AppCoordinatorUtil;->s\(' "$OUT/original"/smali* --include='*.smali' 2>/dev/null | sort -u)
echo "Preserved focused extraction candidate classes: $count"

# Preserve the complete legacy rewarded-ad gate attached to the YouTube
# download button, including its ViewModel and generated callback/lambda classes.
mkdir -p "$OUT/source/youtube-rewarded-ad-flow"
while IFS= read -r src; do
  [ -f "$src" ] || continue
  cp --parents "$src" "$OUT/source/youtube-rewarded-ad-flow"
  echo "Preserved rewarded-ad flow class: $src"
done < <(grep -RIlE 'ChooseFormatAdRewardViewModel|ChooseFormatAdRewardViewBinder|ChooseFormatAdReward' "$OUT/original"/smali* --include='*.smali' 2>/dev/null | sort -u)

# Preserve the concrete continuation callbacks and reward-loader implementations.
while IFS= read -r src; do
  [ -f "$src" ] || continue
  cp --parents "$src" "$OUT/source/youtube-rewarded-ad-flow"
  echo "Preserved reward continuation dependency: $src"
done < <(find "$OUT/original"/smali* -type f \\( \
  -name 'fn6.smali' -o -name 'gn6.smali' -o -name 'hn6.smali' -o \
  -name 'RewardLoader*.smali' -o -name 'GuideRewardLoader*.smali' -o \
  -name 'AdRewardLoader*.smali' \\) -print 2>/dev/null | sort -u)

# Preserve the concrete extractor bridge and task-to-download-request adapters.
# These classes are needed to replace only URL extraction while retaining the
# existing download queue, quality selection, progress, and history pipeline.
mkdir -p "$OUT/source/extractor-runtime"
for rel in \
  'com/snaptube/premium/extractor/BaseVideoUrlExtractor.smali' \
  'com/snaptube/premium/app/PhoenixApplication.smali' \
  'com/snaptube/taskManager/task/video/b.smali' \
  'o/c57.smali' \
  'o/q59.smali' \
  'o/fvb.smali' \
  'o/vg3.smali' \
  'o/yz6.smali'; do
  src=$(find "$OUT/original"/smali* -path "*/$rel" -print -quit)
  if [ -n "$src" ]; then
    cp --parents "$src" "$OUT/source/extractor-runtime"
    echo "Preserved extractor runtime class: $src"
  else
    echo "NOTE: extractor runtime class not found in original APK: $rel"
  fi
done
# Also preserve any additional classes in the central extractor and video-task
# packages, because their call signatures may be split across helper classes.
for package in \
  'com/snaptube/premium/extractor' \
  'com/snaptube/taskManager/task/video'; do
  find "$OUT/original"/smali* -path "*/$package/*.smali" -exec cp --parents {} "$OUT/source/extractor-runtime" \; 2>/dev/null || true
done

find "$OUT/original" -path '*/AndroidManifest.xml' -exec cp {} "$OUT/AndroidManifest.original.xml" \;
find "$OUT/original/res" -type f \( -name '*.xml' \) | grep -E 'layout|values' | while read -r f; do
  if grep -qE 'check_for_updates|about_update_up_to_date|about_dialog_version' "$f"; then
    cp --parents "$f" "$OUT"
  fi
done
rm -rf "$OUT/original"
echo "Original APK diagnostics collected."
