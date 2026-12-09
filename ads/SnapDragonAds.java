package com.snapdragon.customer.ads;

import android.app.Activity;
import android.app.Dialog;
import android.content.Context;
import android.content.Intent;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Handler;
import android.os.Looper;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
import android.view.WindowManager;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.VideoView;


import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicBoolean;

/**
 * First-party SnapDragon ad client and presentation layer.
 *
 * Public entry points:
 *   loadBanner(context, host, placement)
 *   showInterstitial(activity, placement)
 *
 * All network/media failures are deliberately fail-open: they are swallowed and
 * never block the caller's UI thread or app navigation.
 */
public final class SnapDragonAds {
    private static final String ADS_CONFIG_ASSET = "snapdragon_ads_config.json";
    private static final String BANNER_TAG_PREFIX = "snapdragon_ads_banner:";
    private static final int CONNECT_TIMEOUT_MS = 5000;
    private static final int READ_TIMEOUT_MS = 8000;
    private static final int MAX_JSON_BYTES = 256 * 1024;
    private static final int MAX_IMAGE_BYTES = 4 * 1024 * 1024;
    private static final ExecutorService IO = Executors.newFixedThreadPool(2);
    private static final ConcurrentHashMap<String, Long> LAST_INTERSTITIAL =
            new ConcurrentHashMap<String, Long>();
    private static final long INTERSTITIAL_COOLDOWN_MS = 3 * 60 * 1000L;

    private SnapDragonAds() {}

    private static final class Ad {
        String id;
        String title;
        String message;
        String placement;
        String mediaUrl;
        String mediaType;
        String targetUrl;
        String type;
        int widthDp;
        int heightDp;
        int closeDelaySeconds;

        static Ad fromJson(JSONObject value) {
            Ad ad = new Ad();
            ad.id = value.optString("id", "");
            ad.title = value.optString("title", "");
            ad.message = value.optString("message", "");
            ad.placement = value.optString("placement", "");
            ad.mediaUrl = https(value.optString("media_url", ""));
            ad.mediaType = value.optString("media_type", "");
            ad.targetUrl = https(value.optString("target_url", ""));
            ad.type = value.optString("type", "");
            ad.widthDp = Math.max(0, Math.min(2000, value.optInt("width_dp", 0)));
            ad.heightDp = Math.max(0, Math.min(2000, value.optInt("height_dp", 0)));
            ad.closeDelaySeconds = Math.max(0, Math.min(30, value.optInt("close_delay_seconds", 0)));
            if (ad.id.length() == 0 || ad.id.length() > 64) return null;
            if (ad.title.length() > 160) ad.title = ad.title.substring(0, 160);
            if (ad.message.length() > 2000) ad.message = ad.message.substring(0, 2000);
            if (!"image".equals(ad.mediaType) && !"video".equals(ad.mediaType)) {
                ad.mediaType = "";
            }
            return ad;
        }
    }

    private static String https(String value) {
        if (value == null || value.length() == 0 || value.length() > 2048) return "";
        try {
            Uri uri = Uri.parse(value);
            if (!"https".equalsIgnoreCase(uri.getScheme())) return "";
            if (uri.getHost() == null || uri.getUserInfo() != null) return "";
            return uri.toString();
        } catch (Throwable ignored) {
            return "";
        }
    }

    private static String serverBase(Context context) {
        if (context == null) return "";
        InputStream input = null;
        try {
            input = context.getAssets().open(ADS_CONFIG_ASSET);
            ByteArrayOutputStream output = new ByteArrayOutputStream();
            byte[] buffer = new byte[1024];
            int total = 0;
            int count;
            while ((count = input.read(buffer)) != -1) {
                total += count;
                if (total > 4096) return "";
                output.write(buffer, 0, count);
            }
            JSONObject config = new JSONObject(new String(output.toByteArray(), "UTF-8"));
            String base = config.optString("server_url", "").trim();
            if (base.length() == 0 || base.length() > 512) return "";
            Uri uri = Uri.parse(base);
            if (!"https".equalsIgnoreCase(uri.getScheme()) || uri.getHost() == null
                    || uri.getUserInfo() != null || uri.getQuery() != null
                    || uri.getFragment() != null) return "";
            String path = uri.getPath();
            if (path != null && path.length() > 0 && !"/".equals(path)) return "";
            while (base.endsWith("/")) base = base.substring(0, base.length() - 1);
            return base;
        } catch (Throwable ignored) {
            return "";
        } finally {
            try { if (input != null) input.close(); } catch (Throwable ignored) {}
        }
    }

    private static final String[] PHASE_ONE_PLACEMENTS = {
            "NATIVE_MYFILE_ALL_PLAY_LIST",
            "NATIVE_BROWSER_BANNER",
            "NATIVE_YOUTUBE_DETAILS_TOP_BANNER",
            "NATIVE_YOUTUBE_DETAILS_BANNER",
            "SEARCH_VIDEO_RESULT",
            "START_DOWNLOAD_INTERSTITIAL"
    };

    private static String normalizePlacement(String placement) {
        if (placement == null) return "";
        String value = placement.trim();
        String lower = value.toLowerCase(java.util.Locale.ROOT);
        if ("native_myfile_all_play_list".equals(lower) || "myfile_all_play_list".equals(lower)
                || "my_files_banner".equals(lower) || "play_list".equals(lower)) return "NATIVE_MYFILE_ALL_PLAY_LIST";
        if ("native_browser_banner".equals(lower) || "browser_banner".equals(lower)) return "NATIVE_BROWSER_BANNER";
        if ("native_youtube_details_top_banner".equals(lower) || "youtube_details_top_banner".equals(lower)) return "NATIVE_YOUTUBE_DETAILS_TOP_BANNER";
        if ("native_youtube_details_banner".equals(lower) || "youtube_details_banner".equals(lower)) return "NATIVE_YOUTUBE_DETAILS_BANNER";
        if ("search_video_result".equals(lower)) return "SEARCH_VIDEO_RESULT";
        if ("start_download_interstitial".equals(lower) || "download_start".equals(lower)) return "START_DOWNLOAD_INTERSTITIAL";
        if ("banner_video_info".equals(lower)) return "BANNER_VIDEO_INFO";
        if ("interstitial_launch".equals(lower) || "splash_launch".equals(lower)) return "INTERSTITIAL_LAUNCH";
        if ("phone_boost_interstitial".equals(lower)) return "PHONE_BOOST_INTERSTITIAL";
        if ("clean_interstitial".equals(lower)) return "CLEAN_INTERSTITIAL";
        if ("battery_saver_interstitial".equals(lower)) return "BATTERY_SAVER_INTERSTITIAL";
        if ("native_youtube_feedstream".equals(lower) || "youtube_feedstream".equals(lower)) return "NATIVE_YOUTUBE_FEEDSTREAM";
        if ("my_file_task".equals(lower)) return "MY_FILE_TASK";
        if ("download_outside_reward".equals(lower)) return "DOWNLOAD_OUTSIDE_REWARD";
        if ("audio_preview".equals(lower)) return "AUDIO_PREVIEW";
        if ("batch_download_reward".equals(lower)) return "BATCH_DOWNLOAD_REWARD";
        if ("hot_splash".equals(lower)) return "HOT_SPLASH";
        for (String allowed : PHASE_ONE_PLACEMENTS) if (allowed.equals(value)) return allowed;
        // Legacy app placements are not all in the six-name phase-one alias table.
        // Normalize every remaining placement case-insensitively so Admin's lowercase
        // IDs match the APK's historical uppercase/lowercase placement aliases.
        return lower;
    }

    private static List<Ad> fetchAds(Context context, String placement) {
        HttpURLConnection connection = null;
        InputStream input = null;
        try {
            String api = serverBase(context);
            if (api.length() == 0) return new ArrayList<Ad>();
            String requestedPlacement = normalizePlacement(placement);
            if (requestedPlacement.length() == 0) return new ArrayList<Ad>();
            String endpoint = api + "/api/app/ads?placement=" + Uri.encode(requestedPlacement);
            connection = (HttpURLConnection) new URL(endpoint).openConnection();
            connection.setRequestMethod("GET");
            connection.setConnectTimeout(CONNECT_TIMEOUT_MS);
            connection.setReadTimeout(READ_TIMEOUT_MS);
            connection.setUseCaches(false);
            connection.setInstanceFollowRedirects(false);
            connection.setRequestProperty("Accept", "application/json");
            if (connection.getResponseCode() != 200) return new ArrayList<Ad>();
            input = connection.getInputStream();
            ByteArrayOutputStream output = new ByteArrayOutputStream();
            byte[] buffer = new byte[4096];
            int total = 0;
            int count;
            while ((count = input.read(buffer)) != -1) {
                total += count;
                if (total > MAX_JSON_BYTES) return new ArrayList<Ad>();
                output.write(buffer, 0, count);
            }
            JSONObject root = new JSONObject(new String(output.toByteArray(), "UTF-8"));
            JSONArray array = root.optJSONArray("ads");
            List<Ad> result = new ArrayList<Ad>();
            if (array == null) return result;
            for (int i = 0; i < array.length(); i++) {
                JSONObject item = array.optJSONObject(i);
                if (item == null) continue;
                Ad ad = Ad.fromJson(item);
                if (ad != null) result.add(ad);
            }
            return result;
        } catch (Throwable ignored) {
            return new ArrayList<Ad>();
        } finally {
            try { if (input != null) input.close(); } catch (Throwable ignored) {}
            try { if (connection != null) connection.disconnect(); } catch (Throwable ignored) {}
        }
    }

    private static Ad select(List<Ad> ads, String placement, boolean interstitial) {
        String requestedPlacement = normalizePlacement(placement);
        for (Ad ad : ads) {
            if (!requestedPlacement.equals(normalizePlacement(ad.placement))) continue;
            if (interstitial) {
                if ("interstitial".equals(ad.type)) return ad;
            } else if ("banner".equals(ad.type) || "native".equals(ad.type)
                    || "video".equals(ad.type)) {
                return ad;
            }
        }
        return null;
    }

    private static Ad selectVideo(List<Ad> ads, String placement) {
        if (placement == null || placement.length() == 0) return null;
        for (Ad ad : ads) {
            if (normalizePlacement(placement).equals(normalizePlacement(ad.placement)) && "video".equals(ad.type)
                    && "video".equals(ad.mediaType) && ad.mediaUrl.length() > 0) return ad;
        }
        return null;
    }

    private static void postEvent(final Context context, final String adId, final String event) {
        if (adId == null || !adId.matches("[A-Za-z0-9-]{1,64}")) return;
        IO.execute(new Runnable() {
            @Override public void run() {
                HttpURLConnection connection = null;
                try {
                    String api = serverBase(context);
                    if (api.length() == 0) return;
                    URL url = new URL(api + "/api/app/ads/" + adId + "/" + event);
                    connection = (HttpURLConnection) url.openConnection();
                    connection.setRequestMethod("POST");
                    connection.setConnectTimeout(CONNECT_TIMEOUT_MS);
                    connection.setReadTimeout(READ_TIMEOUT_MS);
                    connection.setUseCaches(false);
                    connection.setDoOutput(true);
                    connection.setFixedLengthStreamingMode(0);
                    connection.getResponseCode();
                } catch (Throwable ignored) {
                    // Analytics are best-effort and must never affect navigation.
                } finally {
                    try { if (connection != null) connection.disconnect(); } catch (Throwable ignored) {}
                }
            }
        });
    }

    /** Render a first-party campaign inside the original native-ad ViewGroup host. */
    public static void loadLegacyAdView(final Context context, final Object legacyAdView,
                                        final String placement) {
        if (context == null || !(legacyAdView instanceof ViewGroup)
                || placement == null || placement.trim().length() == 0) return;
        try {
            ViewGroup host = (ViewGroup) legacyAdView;
            loadBanner(context, host, placement.trim());
        } catch (Throwable ignored) {
            // A missing or incompatible legacy host must not interrupt list rendering.
        }
    }

    /** Render an inline first-party video campaign in the original SDK player host. */
    public static void loadVideoAd(final Context context, final ViewGroup host,
                                   final String placement) {
        if (context == null || host == null || placement == null || placement.trim().length() == 0) return;
        host.setVisibility(View.GONE);
        IO.execute(new Runnable() {
            @Override public void run() {
                final Ad ad = selectVideo(fetchAds(context, placement.trim()), normalizePlacement(placement));
                if (ad == null) return;
                host.post(new Runnable() {
                    @Override public void run() {
                        try {
                            if (host.getWindowToken() == null) return;
                            host.removeAllViews();
                            final VideoView video = new VideoView(host.getContext());
                            FrameLayout.LayoutParams videoParams = new FrameLayout.LayoutParams(
                                    ad.widthDp > 0 ? dp(host.getContext(), ad.widthDp) : ViewGroup.LayoutParams.MATCH_PARENT,
                                    ad.heightDp > 0 ? dp(host.getContext(), ad.heightDp) : ViewGroup.LayoutParams.MATCH_PARENT,
                                    Gravity.CENTER);
                            host.addView(video, videoParams);
                            video.setOnPreparedListener(player -> {
                                try {
                                    player.setLooping(false);
                                    player.setVolume(1f, 1f);
                                    video.start();
                                    postEvent(context, ad.id, "impression");
                                } catch (Throwable ignored) {
                                    host.setVisibility(View.GONE);
                                }
                            });
                            video.setOnCompletionListener(player -> host.setVisibility(View.GONE));
                            video.setOnErrorListener((player, what, extra) -> {
                                host.setVisibility(View.GONE);
                                return true;
                            });
                            video.setOnClickListener(view -> openAd(context, ad));
                            if (ad.title.length() > 0) {
                                TextView title = new TextView(host.getContext());
                                title.setText(ad.title);
                                title.setTextColor(Color.WHITE);
                                title.setTextSize(14);
                                title.setBackgroundColor(Color.argb(150, 0, 0, 0));
                                FrameLayout.LayoutParams titleParams = new FrameLayout.LayoutParams(
                                        ViewGroup.LayoutParams.MATCH_PARENT,
                                        ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.BOTTOM);
                                host.addView(title, titleParams);
                                title.setOnClickListener(view -> openAd(context, ad));
                            }
                            TextView close = new TextView(host.getContext());
                            close.setText("×");
                            close.setTextColor(Color.WHITE);
                            close.setTextSize(28);
                            close.setGravity(Gravity.CENTER);
                            close.setBackgroundColor(Color.argb(170, 0, 0, 0));
                            FrameLayout.LayoutParams closeParams = new FrameLayout.LayoutParams(
                                    dp(host.getContext(), 40), dp(host.getContext(), 40), Gravity.TOP | Gravity.END);
                            host.addView(close, closeParams);
                            close.setOnClickListener(view -> {
                                try { video.stopPlayback(); } catch (Throwable ignored) {}
                                host.setVisibility(View.GONE);
                                host.removeAllViews();
                            });
                            host.setVisibility(View.VISIBLE);
                            video.setVideoURI(Uri.parse(ad.mediaUrl));
                        } catch (Throwable ignored) {
                            host.setVisibility(View.GONE);
                        }
                    }
                });
            }
        });
    }

    /** Fetch and attach a banner without blocking the caller. */
    public static void loadBanner(final Context context, final ViewGroup host,
                                  final String placement) {
        if (context == null || host == null || placement == null || placement.length() == 0) return;
        // Do not leave an empty legacy SDK slot visible while the first-party
        // campaign is fetched, or when the Worker returns no matching campaign.
        host.setVisibility(View.GONE);
        IO.execute(new Runnable() {
            @Override public void run() {
                final String requestedPlacement = normalizePlacement(placement);
                final Ad ad = select(fetchAds(context, requestedPlacement), requestedPlacement, false);
                if (ad == null) return;
                try {
                    host.post(new Runnable() {
                        @Override public void run() {
                            try {
                                if (host.getContext() == null) return;
                                // The legacy My Files AdView host can remain GONE after its
                                // network loader is disabled. Make the first-party slot visible.
                                host.setVisibility(View.VISIBLE);
                                final String tag = BANNER_TAG_PREFIX + placement + ":" + ad.id;
                                for (int i = host.getChildCount() - 1; i >= 0; i--) {
                                    View child = host.getChildAt(i);
                                    Object childTag = child.getTag();
                                    if (childTag instanceof String
                                            && ((String) childTag).startsWith(BANNER_TAG_PREFIX)) {
                                        if (tag.equals(childTag)) return;
                                        host.removeViewAt(i);
                                    }
                                }
                                final FrameLayout slot = new FrameLayout(context);
                                slot.setTag(tag);
                                final View banner = createBanner(context, ad);
                                slot.addView(banner, new FrameLayout.LayoutParams(
                                        ViewGroup.LayoutParams.MATCH_PARENT,
                                        ViewGroup.LayoutParams.MATCH_PARENT));
                                ViewGroup.LayoutParams params = new ViewGroup.LayoutParams(
                                        ad.widthDp > 0 ? dp(context, ad.widthDp) : ViewGroup.LayoutParams.MATCH_PARENT,
                                        ad.heightDp > 0 ? dp(context, ad.heightDp) : resolveBannerHeight(context, host));
                                final AtomicBoolean counted = new AtomicBoolean(false);
                                banner.addOnAttachStateChangeListener(new View.OnAttachStateChangeListener() {
                                    @Override public void onViewAttachedToWindow(View view) {
                                        if (view.isShown() && counted.compareAndSet(false, true)) {
                                            postEvent(context, ad.id, "impression");
                                        }
                                    }
                                    @Override public void onViewDetachedFromWindow(View view) {}
                                });
                                host.addView(slot, params);
                                banner.post(new Runnable() {
                                    @Override public void run() {
                                        if (banner.isShown() && counted.compareAndSet(false, true)) {
                                            postEvent(context, ad.id, "impression");
                                        }
                                    }
                                });
                            } catch (Throwable ignored) {}
                        }
                    });
                } catch (Throwable ignored) {}
            }
        });
    }

    /** Route legacy feed placement callbacks into the first-party Worker campaign renderer. */
    public static void loadFragmentBanner(final Object fragment, final String placement) {
        if (fragment == null || placement == null || placement.trim().length() == 0) return;
        try {
            // Keep this DEX injectable with android.jar alone; resolve Fragment APIs reflectively.
            final Context context = (Context) fragment.getClass().getMethod("getContext").invoke(fragment);
            final View root = (View) fragment.getClass().getMethod("getView").invoke(fragment);
            if (context == null || !(root instanceof ViewGroup)) return;
            loadBanner(context, (ViewGroup) root, placement.trim());
        } catch (Throwable ignored) {
            // A missing/detached feed host must never interrupt navigation or content loading.
        }
    }

    private static View createBanner(final Context context, final Ad ad) {
        LinearLayout card = new LinearLayout(context);
        card.setOrientation(LinearLayout.HORIZONTAL);
        card.setGravity(Gravity.CENTER_VERTICAL);
        card.setPadding(dp(context, 10), dp(context, 8), dp(context, 10), dp(context, 8));
        GradientDrawable background = new GradientDrawable();
        background.setColor(Color.rgb(28, 31, 38));
        background.setCornerRadius(dp(context, 12));
        card.setBackground(background);

        FrameLayout media = new FrameLayout(context);
        LinearLayout.LayoutParams mediaParams = new LinearLayout.LayoutParams(dp(context, 112),
                ViewGroup.LayoutParams.MATCH_PARENT);
        mediaParams.rightMargin = dp(context, 10);
        card.addView(media, mediaParams);
        addMedia(context, media, ad, false);

        LinearLayout copy = new LinearLayout(context);
        copy.setOrientation(LinearLayout.VERTICAL);
        copy.setGravity(Gravity.CENTER_VERTICAL);
        card.addView(copy, new LinearLayout.LayoutParams(0,
                ViewGroup.LayoutParams.MATCH_PARENT, 1f));

        TextView title = new TextView(context);
        title.setText(ad.title);
        title.setTextColor(Color.WHITE);
        title.setTextSize(14);
        title.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        copy.addView(title);

        if (ad.message.length() > 0) {
            TextView message = new TextView(context);
            message.setText(ad.message);
            message.setTextColor(Color.LTGRAY);
            message.setTextSize(12);
            message.setMaxLines(3);
            copy.addView(message);
        }

        TextView label = new TextView(context);
        label.setText("Sponsored");
        label.setTextColor(Color.rgb(170, 180, 195));
        label.setTextSize(10);
        LinearLayout.LayoutParams labelParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        labelParams.topMargin = dp(context, 4);
        copy.addView(label, labelParams);

        card.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View view) { openAd(context, ad); }
        });
        return card;
    }

    /**
     * Show a server-managed rewarded video. The callback mirrors the legacy
     * RewardLoader callback: REWARDED after full playback, null on no-fill,
     * playback error, or user dismissal. This keeps the original download
     * continuation fail-open and never calls an external ad SDK.
     */
    public static void showRewarded(final Context context, final String placement,
                                    final Object callback) {
        if (!(context instanceof Activity) || placement == null || placement.length() == 0) {
            invokeRewardCallback(callback, null);
            return;
        }
        final Activity activity = (Activity) context;
        if (activity.isFinishing() || activity.isDestroyed()) {
            invokeRewardCallback(callback, null);
            return;
        }
        IO.execute(new Runnable() {
            @Override public void run() {
                final Ad ad = selectRewarded(fetchAds(activity, placement.trim()), normalizePlacement(placement));
                activity.runOnUiThread(new Runnable() {
                    @Override public void run() {
                        if (activity.isFinishing() || activity.isDestroyed()
                                || ad == null || ad.mediaUrl.length() == 0) {
                            invokeRewardCallback(callback, null);
                            return;
                        }
                        showRewardedVideo(activity, ad, callback);
                    }
                });
            }
        });
    }

    private static Ad selectRewarded(List<Ad> ads, String placement) {
        for (Ad ad : ads) {
            if (normalizePlacement(placement).equals(normalizePlacement(ad.placement)) && "video".equals(ad.type)
                    && "video".equals(ad.mediaType) && ad.mediaUrl.length() > 0) return ad;
        }
        return null;
    }

    private static void invokeRewardCallback(Object callback, Object result) {
        if (callback == null) return;
        try {
            callback.getClass().getMethod("invoke", Object.class).invoke(callback, result);
        } catch (Throwable ignored) {
            // Callback errors must not crash the download UI.
        }
    }

    private static void showRewardedVideo(final Activity activity, final Ad ad,
                                          final Object callback) {
        final AtomicBoolean completed = new AtomicBoolean(false);
        final Dialog dialog = new Dialog(activity, android.R.style.Theme_Black_NoTitleBar_Fullscreen);
        LinearLayout root = new LinearLayout(activity);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setGravity(Gravity.CENTER);
        root.setPadding(dp(activity, 16), dp(activity, 24), dp(activity, 16), dp(activity, 24));
        root.setBackgroundColor(Color.rgb(10, 12, 16));

        TextView title = new TextView(activity);
        title.setText(ad.title);
        title.setTextColor(Color.WHITE);
        title.setTextSize(20);
        title.setGravity(Gravity.CENTER);
        root.addView(title, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        final VideoView video = new VideoView(activity);
        LinearLayout.LayoutParams videoParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f);
        videoParams.topMargin = dp(activity, 16);
        videoParams.bottomMargin = dp(activity, 16);
        root.addView(video, videoParams);

        TextView notice = new TextView(activity);
        notice.setText("Watch the video to continue your download");
        notice.setTextColor(Color.LTGRAY);
        notice.setTextSize(13);
        notice.setGravity(Gravity.CENTER);
        root.addView(notice, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        Runnable failOpen = new Runnable() {
            @Override public void run() {
                if (completed.compareAndSet(false, true)) {
                    try { if (dialog.isShowing()) dialog.dismiss(); } catch (Throwable ignored) {}
                    invokeRewardCallback(callback, null);
                }
            }
        };
        dialog.setContentView(root);
        dialog.setCancelable(true);
        dialog.setOnCancelListener(dialogInterface -> failOpen.run());
        dialog.setOnDismissListener(dialogInterface -> {
            if (completed.compareAndSet(false, true)) invokeRewardCallback(callback, null);
        });
        Window window = dialog.getWindow();
        if (window != null) window.setLayout(WindowManager.LayoutParams.MATCH_PARENT,
                WindowManager.LayoutParams.MATCH_PARENT);
        try {
            video.setOnPreparedListener(player -> {
                try {
                    player.setLooping(false);
                    player.setVolume(1f, 1f);
                    player.start();
                } catch (Throwable ignored) { failOpen.run(); }
            });
            video.setOnCompletionListener(player -> {
                if (completed.compareAndSet(false, true)) {
                    try { dialog.dismiss(); } catch (Throwable ignored) {}
                    Object rewarded = null;
                    try {
                        Class<?> resultClass = Class.forName(
                                "com.snaptube.plugin.extension.nonlifecycle.ad.RewardLoader$RewardedResult");
                        rewarded = resultClass.getField("REWARDED").get(null);
                    } catch (Throwable ignored) {}
                    invokeRewardCallback(callback, rewarded);
                }
            });
            video.setOnErrorListener((player, what, extra) -> {
                failOpen.run();
                return true;
            });
            dialog.show();
            postEvent(activity, ad.id, "impression");
            video.setVideoURI(Uri.parse(ad.mediaUrl));
            video.start();
        } catch (Throwable ignored) {
            failOpen.run();
        }
    }

    /** Show a full-screen interstitial at a caller-selected natural transition. */
    public static void showInterstitial(final Activity activity, final String placement) {
        if (activity == null || activity.isFinishing() || activity.isDestroyed()
                || placement == null || placement.length() == 0) return;
        final long now = System.currentTimeMillis();
        // Serialize the check-and-set so concurrent FINISH callbacks cannot both pass.
        synchronized (LAST_INTERSTITIAL) {
            Long last = LAST_INTERSTITIAL.get(placement);
            if (last != null && now - last.longValue() < INTERSTITIAL_COOLDOWN_MS) return;
            LAST_INTERSTITIAL.put(placement, Long.valueOf(now));
        }

        IO.execute(new Runnable() {
            @Override public void run() {
                final String requestedPlacement = normalizePlacement(placement);
                final Ad ad = select(fetchAds(activity, requestedPlacement), requestedPlacement, true);
                if (ad == null) {
                    LAST_INTERSTITIAL.remove(placement);
                    return;
                }
                activity.runOnUiThread(new Runnable() {
                    @Override public void run() {
                        try {
                            if (activity.isFinishing() || activity.isDestroyed()) return;
                            showDialog(activity, ad);
                        } catch (Throwable ignored) {
                            LAST_INTERSTITIAL.remove(placement);
                        }
                    }
                });
            }
        });
    }

    private static void showDialog(final Activity activity, final Ad ad) {
        final Dialog dialog = new Dialog(activity, android.R.style.Theme_Black_NoTitleBar_Fullscreen);
        FrameLayout root = new FrameLayout(activity);
        root.setBackgroundColor(Color.rgb(12, 14, 18));

        LinearLayout content = new LinearLayout(activity);
        content.setOrientation(LinearLayout.VERTICAL);
        content.setGravity(Gravity.CENTER);
        content.setPadding(dp(activity, 24), dp(activity, 48), dp(activity, 24), dp(activity, 24));
        FrameLayout.LayoutParams contentParams = new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT);
        root.addView(content, contentParams);

        FrameLayout media = new FrameLayout(activity);
        LinearLayout.LayoutParams mediaParams = new LinearLayout.LayoutParams(
                ad.widthDp > 0 ? dp(activity, ad.widthDp) : ViewGroup.LayoutParams.MATCH_PARENT,
                ad.heightDp > 0 ? dp(activity, ad.heightDp) : 0,
                ad.heightDp > 0 ? 0f : 1f);
        content.addView(media, mediaParams);
        addMedia(activity, media, ad, true);

        TextView title = new TextView(activity);
        title.setText(ad.title);
        title.setTextColor(Color.WHITE);
        title.setTextSize(22);
        title.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        title.setGravity(Gravity.CENTER);
        LinearLayout.LayoutParams titleParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        titleParams.topMargin = dp(activity, 18);
        content.addView(title, titleParams);

        if (ad.message.length() > 0) {
            TextView message = new TextView(activity);
            message.setText(ad.message);
            message.setTextColor(Color.LTGRAY);
            message.setTextSize(15);
            message.setGravity(Gravity.CENTER);
            LinearLayout.LayoutParams messageParams = new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            messageParams.topMargin = dp(activity, 8);
            content.addView(message, messageParams);
        }

        TextView sponsored = new TextView(activity);
        sponsored.setText("Sponsored");
        sponsored.setTextColor(Color.GRAY);
        sponsored.setTextSize(11);
        content.addView(sponsored);

        TextView close = new TextView(activity);
        close.setText(ad.closeDelaySeconds > 0 ? String.valueOf(ad.closeDelaySeconds) : "×");
        close.setTextColor(Color.WHITE);
        close.setTextSize(34);
        close.setGravity(Gravity.CENTER);
        close.setContentDescription("Close advertisement");
        close.setFocusable(true);
        close.setClickable(true);
        GradientDrawable closeBackground = new GradientDrawable();
        closeBackground.setColor(Color.argb(190, 24, 28, 36));
        closeBackground.setCornerRadius(dp(activity, 26));
        close.setBackground(closeBackground);
        FrameLayout.LayoutParams closeParams = new FrameLayout.LayoutParams(dp(activity, 52),
                dp(activity, 52), Gravity.TOP | Gravity.RIGHT);
        root.addView(close, closeParams);
        close.setVisibility(ad.closeDelaySeconds > 0 ? View.GONE : View.VISIBLE);
        close.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View view) { dialog.dismiss(); }
        });

        root.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View view) {
                // The media/copy area is clickable through its own listener below.
            }
        });
        content.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View view) { openAd(activity, ad); dialog.dismiss(); }
        });
        media.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View view) { openAd(activity, ad); dialog.dismiss(); }
        });

        dialog.setContentView(root);
        dialog.setCancelable(ad.closeDelaySeconds == 0);
        if (ad.closeDelaySeconds > 0) {
            final Handler closeHandler = new Handler(Looper.getMainLooper());
            final long deadline = android.os.SystemClock.elapsedRealtime() + ad.closeDelaySeconds * 1000L;
            final Runnable countdown = new Runnable() {
                @Override public void run() {
                    if (!dialog.isShowing()) return;
                    long remaining = Math.max(0L, deadline - android.os.SystemClock.elapsedRealtime());
                    if (remaining <= 0L) {
                        close.setText("×");
                        close.setVisibility(View.VISIBLE);
                        dialog.setCancelable(true);
                    } else {
                        close.setText(String.valueOf((remaining + 999L) / 1000L));
                        closeHandler.postDelayed(this, 250L);
                    }
                }
            };
            dialog.setOnDismissListener(ignored -> closeHandler.removeCallbacks(countdown));
            closeHandler.post(countdown);
        }
        Window window = dialog.getWindow();
        if (window != null) {
            window.setLayout(WindowManager.LayoutParams.MATCH_PARENT,
                    WindowManager.LayoutParams.MATCH_PARENT);
        }
        dialog.setOnShowListener(null);
        dialog.show();
        postEvent(activity, ad.id, "impression");
    }

    private static void addMedia(final Context context, final FrameLayout target,
                                 final Ad ad, boolean large) {
        if (ad.mediaUrl.length() == 0) return;
        if ("video".equals(ad.mediaType)) {
            try {
                VideoView video = new VideoView(context);
                target.addView(video, new FrameLayout.LayoutParams(
                        ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
                video.setVideoURI(Uri.parse(ad.mediaUrl));
                video.setOnPreparedListener(player -> {
                    try {
                        player.setLooping(true);
                        player.setVolume(0f, 0f);
                        player.start();
                    } catch (Throwable ignored) {}
                });
                video.setOnErrorListener((player, what, extra) -> true);
            } catch (Throwable ignored) {}
            return;
        }
        final ImageView image = new ImageView(context);
        image.setScaleType(ImageView.ScaleType.CENTER_CROP);
        target.addView(image, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        IO.execute(new Runnable() {
            @Override public void run() {
                HttpURLConnection connection = null;
                InputStream input = null;
                try {
                    connection = (HttpURLConnection) new URL(ad.mediaUrl).openConnection();
                    connection.setConnectTimeout(CONNECT_TIMEOUT_MS);
                    connection.setReadTimeout(READ_TIMEOUT_MS);
                    // Ad media hosts commonly redirect to a CDN or signed image URL.
                    // Follow HTTPS redirects so a valid Admin campaign image is not silently blank.
                    connection.setInstanceFollowRedirects(true);
                    connection.setUseCaches(true);
                    if (connection.getResponseCode() != 200) return;
                    input = connection.getInputStream();
                    ByteArrayOutputStream output = new ByteArrayOutputStream();
                    byte[] buffer = new byte[8192];
                    int total = 0;
                    int count;
                    while ((count = input.read(buffer)) != -1) {
                        total += count;
                        if (total > MAX_IMAGE_BYTES) return;
                        output.write(buffer, 0, count);
                    }
                    final Bitmap bitmap = BitmapFactory.decodeByteArray(output.toByteArray(),
                            0, output.size());
                    if (bitmap != null) image.post(new Runnable() {
                        @Override public void run() {
                            try { image.setImageBitmap(bitmap); } catch (Throwable ignored) {}
                        }
                    });
                } catch (Throwable ignored) {
                } finally {
                    try { if (input != null) input.close(); } catch (Throwable ignored) {}
                    try { if (connection != null) connection.disconnect(); } catch (Throwable ignored) {}
                }
            }
        });
    }

    private static void openAd(Context context, Ad ad) {
        if (ad == null || ad.targetUrl.length() == 0) return;
        postEvent(context, ad.id, "click");
        try {
            Intent intent = new Intent(Intent.ACTION_VIEW, Uri.parse(ad.targetUrl));
            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            context.startActivity(intent);
        } catch (Throwable ignored) {}
    }

    /**
     * Let a fixed-size host retain its original APK layout dimensions. If the host
     * is wrap-content/unmeasured, use a compact fallback rather than forcing 176dp.
     */
    private static int resolveBannerHeight(Context context, ViewGroup host) {
        try {
            ViewGroup.LayoutParams hostParams = host.getLayoutParams();
            if (hostParams != null && hostParams.height > 0) {
                return ViewGroup.LayoutParams.MATCH_PARENT;
            }
            if (host.getMeasuredHeight() > 0) {
                return ViewGroup.LayoutParams.MATCH_PARENT;
            }
        } catch (Throwable ignored) {}
        return dp(context, 120);
    }

    private static int dp(Context context, int value) {
        try {
            return (int) (value * context.getResources().getDisplayMetrics().density + 0.5f);
        } catch (Throwable ignored) {
            return value;
        }
    }
}

    // Rebuild trigger after validated admin ad presentation changes.
