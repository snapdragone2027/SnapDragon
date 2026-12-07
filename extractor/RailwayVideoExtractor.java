package com.snapdragon.extractor;

import android.net.Uri;
import android.util.Log;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;

public final class RailwayVideoExtractor {
    private static final String TAG = "SnapDragonRailway";
    private static final String CLOUDFLARE_WORKER_URL = "https://snapdragon.bbtt77290.workers.dev";
    private static final String EXTRACT_PATH = "/api/app/video/extract?url=";
    private static final String DOWNLOAD_PREFIX = CLOUDFLARE_WORKER_URL + "/api/app/video/download?";
    private static final String AUDIO_PREFIX = CLOUDFLARE_WORKER_URL + "/api/app/video/audio?";
    private static final String DIRECT_DOWNLOAD_PREFIX = CLOUDFLARE_WORKER_URL + "/api/app/video/download-url?url=";

    private RailwayVideoExtractor() {}

    /**
     * Optional multi-site fallback for supported media pages. This is not the
     * primary customer download path: Phoenix's original on-device extractor
     * runs first, and x1() relays its selected direct Format URL via
     * proxyDownloadUrlIfAvailable().
     */
    public static String extract(String pageUrl) {
        if (pageUrl == null || pageUrl.trim().length() == 0) {
            Log.w(TAG, "SKIP reason=EMPTY_PAGE_URL; native extractor remains enabled");
            return null;
        }

        final Uri pageUri;
        try {
            pageUri = Uri.parse(pageUrl);
        } catch (Exception e) {
            Log.w(TAG, "SKIP reason=UNPARSEABLE_PAGE_URL; native extractor remains enabled", e);
            return null;
        }

        String host = pageUri.getHost();
        if (host == null || !"https".equalsIgnoreCase(pageUri.getScheme())
                || pageUri.getUserInfo() != null
                || (pageUri.getPort() != -1 && pageUri.getPort() != 443)) {
            Log.w(TAG, "SKIP reason=INVALID_OR_NON_HTTPS_URL; native extractor remains enabled");
            return null;
        }
        host = host.toLowerCase();

        // Never log the full page URL; it may contain private tokens or tracking parameters.
        String id = host;
        Log.i(TAG, "START multi-platform host=" + host);

        HttpURLConnection connection = null;
        String stage = "BUILD_REQUEST";
        try {
            String endpoint = CLOUDFLARE_WORKER_URL + EXTRACT_PATH + URLEncoder.encode(pageUrl, "UTF-8");
            URL requestUrl = new URL(endpoint);

            stage = "CONNECT";
            connection = (HttpURLConnection) requestUrl.openConnection();
            connection.setRequestMethod("GET");
            connection.setConnectTimeout(15000);
            // Worker allows 120s and Railway's extraction handler allows 110s.
            // Leave a small response margin without timing out at 60s.
            connection.setReadTimeout(115000);
            connection.setUseCaches(false);
            connection.setInstanceFollowRedirects(false);
            connection.setRequestProperty("Accept", "application/json");

            stage = "HTTP_STATUS";
            int status = connection.getResponseCode();
            if (status == 422) {
                Log.w(TAG, "FALLBACK reason=SITE_UNSUPPORTED_OR_UNAVAILABLE host=" + host
                        + "; native extractor may handle this page");
                return null;
            }
            if (status != HttpURLConnection.HTTP_OK) {
                String responseMessage = connection.getResponseMessage();
                Log.e(TAG, "FAIL stage=HTTP_STATUS status=" + status
                        + " responseMessage=" + safeText(responseMessage));
                throw new ExtractionFailure("SnapDragon server returned HTTP "
                        + status + ". Please retry later.");
            }
            Log.i(TAG, "HTTP_OK status=200 contentType="
                    + safeText(connection.getContentType()));

            stage = "READ_RESPONSE";
            StringBuilder response = new StringBuilder();
            try (InputStream input = connection.getInputStream();
                 BufferedReader reader = new BufferedReader(new InputStreamReader(input, "UTF-8"))) {
                String line;
                while ((line = reader.readLine()) != null) response.append(line);
            }
            if (response.length() == 0) {
                throw fail("EMPTY_RESPONSE", "The SnapDragon server returned an empty response.");
            }

            stage = "PARSE_JSON";
            JSONObject upstream = new JSONObject(response.toString());
            JSONArray sourceFormats = upstream.optJSONArray("formats");
            JSONArray formats = new JSONArray();
            int rejectedFormats = 0;

            if (sourceFormats == null) {
                Log.e(TAG, "FAIL stage=FORMATS reason=Missing or invalid 'formats' array");
            } else {
                for (int i = 0; i < sourceFormats.length(); i++) {
                    JSONObject source = sourceFormats.optJSONObject(i);
                    if (source == null) {
                        rejectedFormats++;
                        Log.w(TAG, "FORMAT_REJECTED index=" + i + " reason=Entry is not a JSON object");
                        continue;
                    }

                    String qualityLabel = source.optString("quality", "");
                    int height = parseHeight(qualityLabel);
                    String downloadUrl = source.optString("url", "");

                    if (height < 144 || height > 2160) {
                        rejectedFormats++;
                        Log.w(TAG, "FORMAT_REJECTED index=" + i + " reason=INVALID_QUALITY"
                                + " quality=" + safeText(qualityLabel) + " parsedHeight=" + height);
                        continue;
                    }
                    if (!downloadUrl.startsWith(DOWNLOAD_PREFIX)) {
                        rejectedFormats++;
                        Log.w(TAG, "FORMAT_REJECTED index=" + i + " reason=INVALID_DOWNLOAD_URL"
                                + " quality=" + safeText(qualityLabel)
                                + " url=" + safeUrlPath(downloadUrl));
                        continue;
                    }

                    JSONObject format = new JSONObject();
                    format.put("alias", qualityLabel);
                    format.put("tag", qualityLabel);
                    format.put("mime", "video/mp4");
                    format.put("size", source.optLong("filesize", source.optLong("filesize_approx", 0)));
                    format.put("playUrl", downloadUrl);
                    format.put("downloadUrl", downloadUrl);
                    format.put("quality", height);
                    format.put("codec", -1);
                    format.put("codec_standard", "h264");
                    format.put("ext", "mp4");
                    format.put("fileSize", source.optLong("filesize", source.optLong("filesize_approx", 0)));
                    format.put("origin_tag", 0);
                    format.put("thumbnail", "");
                    format.put("playable", true);
                    format.put("width", (height * 16) / 9);
                    format.put("height", height);
                    format.put("linkType", 0);
                    formats.put(format);
                }
            }

            Log.i(TAG, "FORMAT_SUMMARY received=" + (sourceFormats == null ? 0 : sourceFormats.length())
                    + " acceptedVideo=" + formats.length() + " rejected=" + rejectedFormats);

            String audioUrl = upstream.optString("audio_url", "");
            if (audioUrl.startsWith(AUDIO_PREFIX)) {
                JSONObject audio = new JSONObject();
                audio.put("alias", "MP3");
                audio.put("tag", "audio_mp3");
                audio.put("mime", "audio/mpeg");
                audio.put("size", 0);
                audio.put("playUrl", audioUrl);
                audio.put("downloadUrl", audioUrl);
                audio.put("quality", 0);
                audio.put("codec", -1);
                audio.put("codec_standard", "mp3");
                audio.put("ext", "mp3");
                audio.put("fileSize", 0);
                audio.put("origin_tag", 0);
                audio.put("thumbnail", "");
                audio.put("playable", true);
                audio.put("width", 0);
                audio.put("height", 0);
                audio.put("linkType", 0);
                formats.put(audio);
            } else if (audioUrl.length() == 0) {
                Log.w(TAG, "AUDIO_OMITTED reason=Missing audio_url");
            } else {
                Log.w(TAG, "AUDIO_OMITTED reason=INVALID_AUDIO_URL url=" + safeUrlPath(audioUrl));
            }

            if (formats.length() == 0) {
                throw fail("NO_VALID_FORMATS",
                        "The server responded, but supplied no supported video or audio formats.");
            }

            stage = "BUILD_VIDEO_INFO";
            JSONObject videoInfo = new JSONObject();
            String title = upstream.optString("title", "Media from " + host);
            videoInfo.put("title", title);
            videoInfo.put("thumbnailUrl", upstream.optString("thumbnailUrl", ""));
            videoInfo.put("durationInSecond", upstream.optLong("duration", 0));
            videoInfo.put("source", pageUrl);
            videoInfo.put("extractorType", "SnapDragonRailway");
            videoInfo.put("titleExtracted", !title.equals("Media from " + host));
            videoInfo.put("formats", formats);
            videoInfo.put("allFormats", formats);

            Log.i(TAG, "SUCCESS host=" + host + " formats=" + formats.length());
            return videoInfo.toString();
        } catch (ExtractionFailure e) {
            Log.w(TAG, "FALLBACK reason=" + e.getMessage()
                    + "; original native extractor remains enabled");
            return null;
        } catch (Exception e) {
            Log.e(TAG, "FALLBACK stage=" + stage + " exception="
                    + e.getClass().getSimpleName() + " message=" + safeText(e.getMessage())
                    + "; original native extractor remains enabled");
            return null;
        } finally {
            if (connection != null) connection.disconnect();
        }
    }


    /**
     * Invoke Railway only after Phoenix's native extractor has failed.
     * The JSON is parsed into the original VideoInfo model by the APK Smali bridge,
     * avoiding any compile-time dependency on classes already packaged in the APK.
     */
    public static String extractVideoInfoJson(String pageUrl) {
        Log.i(TAG, "NATIVE_FALLBACK_ENTER pageUrlPresent=" + (pageUrl != null));
        String json = extract(pageUrl);
        if (json == null) {
            Log.w(TAG, "NATIVE_FALLBACK_EMPTY; native extraction error remains authoritative");
            return null;
        }
        try {
            new JSONObject(json);
            Log.i(TAG, "NATIVE_FALLBACK_JSON_READY length=" + json.length());
            return json;
        } catch (Exception e) {
            Log.e(TAG, "NATIVE_FALLBACK_JSON_INVALID type=" + e.getClass().getSimpleName(), e);
            return null;
        }
    }

    /**
     * Converts a selected, already-extracted format URL into the Railway byte-stream
     * URL only when the relay endpoint is reachable. A null result deliberately leaves
     * Format.downloadUrl untouched so Phoenix downloads the original URL on-device.
     */
    public static String proxyDownloadUrlIfAvailable(String directUrl) {
        Log.i(TAG, "PROXY_CHECK_ENTER directUrlPresent=" + (directUrl != null)
                + " directUrlLength=" + (directUrl == null ? 0 : directUrl.length()));
        if (directUrl == null || directUrl.trim().length() == 0) {
            Log.w(TAG, "PROXY_CHECK_RETURN_NULL reason=EMPTY_DIRECT_URL");
            return null;
        }

        final Uri mediaUri;
        try {
            mediaUri = Uri.parse(directUrl);
        } catch (Exception e) {
            Log.w(TAG, "PROXY_CHECK_RETURN_NULL reason=INVALID_DIRECT_URL");
            return null;
        }

        String host = mediaUri.getHost();
        if (!"https".equalsIgnoreCase(mediaUri.getScheme()) || host == null
                || mediaUri.getUserInfo() != null
                || (mediaUri.getPort() != -1 && mediaUri.getPort() != 443)
                || mediaUri.getFragment() != null) {
            Log.w(TAG, "PROXY_CHECK_RETURN_NULL reason=INVALID_OR_NON_HTTPS_DIRECT_URL");
            return null;
        }
        host = host.toLowerCase();
        // Railway fallback formats already point at this Worker. Re-wrapping that
        // URL as /download-url would send a Worker page URL to the direct-media
        // validator and can turn a valid fallback format into HTTP 422.
        String workerHost = Uri.parse(CLOUDFLARE_WORKER_URL).getHost();
        if (workerHost != null && host.equals(workerHost.toLowerCase())) {
            Log.i(TAG, "PROXY_CHECK_RETURN_NULL reason=ALREADY_WORKER_PROXY_URL host=" + host);
            return null;
        }
        if (host.equals("youtube.com") || host.endsWith(".youtube.com")
                || host.equals("youtu.be") || host.endsWith(".youtu.be")
                || host.equals("youtube-nocookie.com") || host.endsWith(".youtube-nocookie.com")
                || host.equals("youtubei.googleapis.com") || host.endsWith(".youtubei.googleapis.com")
                || host.equals("youtube.googleapis.com") || host.endsWith(".youtube.googleapis.com")) {
            Log.w(TAG, "PROXY_CHECK_RETURN_NULL reason=YOUTUBE_PAGE_OR_API_URL_MUST_STAY_ON_DEVICE");
            return null;
        }

        // YouTube googlevideo URLs can be signed for the extracting device's IP
        // and may depend on the device's request identity. A Railway request has
        // a different source IP, so preserve these URLs for Phoenix's on-device
        // downloader instead of turning them into server-relay URLs.
        if (host.equals("googlevideo.com") || host.endsWith(".googlevideo.com")
                || mediaUri.getQueryParameter("ip") != null) {
            Log.i(TAG, "PROXY_CHECK_RETURN_NULL reason=CLIENT_IP_BOUND_MEDIA_URL"
                    + " host=" + host + " directUrlOmitted=true; native download stays on-device");
            return null;
        }

        try {
            String proxyUrl = DIRECT_DOWNLOAD_PREFIX + URLEncoder.encode(directUrl, "UTF-8");
            // Do not probe the stream here. A preflight request can be rate-limited,
            // time out, or consume the one-use media URL before Phoenix starts downloading.
            // The Worker attaches the private Railway X-API-Key server-side.
            Log.i(TAG, "PROXY_CHECK_RETURN_PROXY_URL result=DEFERRED_TO_WORKER"
                    + " preflight=SKIPPED host=" + host + " directUrlOmitted=true");
            return proxyUrl;
        } catch (Exception e) {
            Log.w(TAG, "PROXY_CHECK_RETURN_NULL reason=URL_ENCODING_FAILED"
                    + " exception=" + e.getClass().getSimpleName());
            return null;
        }
    }

    private static int parseHeight(String quality) {
        if (quality == null || quality.length() < 2
                || quality.charAt(quality.length() - 1) != 'p') {
            return -1;
        }
        try {
            return Integer.parseInt(quality.substring(0, quality.length() - 1));
        } catch (NumberFormatException ignored) {
            return -1;
        }
    }

    private static String safeUrlPath(String value) {
        if (value == null || value.length() == 0) return "<empty>";
        try {
            Uri uri = Uri.parse(value);
            return safeText(uri.getHost()) + safeText(uri.getPath());
        } catch (Exception ignored) {
            return "<unparseable-url>";
        }
    }

    private static String safeText(String value) {
        if (value == null) return "<null>";
        return value.replace('\n', ' ').replace('\r', ' ').replace('\t', ' ');
    }

    private static ExtractionFailure fail(String stage, String message) {
        Log.e(TAG, "FAIL stage=" + stage + " reason=" + message);
        return new ExtractionFailure("SnapDragon: " + message + " (diagnostic: " + stage + ")");
    }

    private static ExtractionFailure fail(String stage, String message, Throwable cause) {
        Log.e(TAG, "FAIL stage=" + stage + " reason=" + message, cause);
        return new ExtractionFailure("SnapDragon: " + message + " (diagnostic: " + stage + ")", cause);
    }

    private static final class ExtractionFailure extends RuntimeException {
        ExtractionFailure(String message) {
            super(message);
        }

        ExtractionFailure(String message, Throwable cause) {
            super(message, cause);
        }
    }
}
