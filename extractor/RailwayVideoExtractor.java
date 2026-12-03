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
    private static final String WORKER = "https://snapdragon.bbtt77290.workers.dev";
    private static final String EXTRACT_PATH = "/api/app/video/extract?id=";
    private static final String DOWNLOAD_PREFIX = WORKER + "/api/app/video/download?";
    private static final String AUDIO_PREFIX = WORKER + "/api/app/video/audio?";

    private RailwayVideoExtractor() {}

    /**
     * Returns null only for non-YouTube URLs, allowing the app's other native
     * extractors to continue working. A YouTube extraction failure throws an
     * ExtractionFailure so BaseVideoUrlExtractor routes it to its normal
     * ExtractResult error callback instead of silently falling back to Snaptube.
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
        if (host == null) {
            Log.w(TAG, "SKIP reason=MISSING_HOST; native extractor remains enabled");
            return null;
        }
        host = host.toLowerCase();

        if (!isYouTubeHost(host)) {
            Log.i(TAG, "SKIP reason=UNSUPPORTED_HOST host=" + host
                    + "; native extractor remains enabled for non-YouTube sites");
            return null;
        }

        String id = pageUri.getQueryParameter("v");
        if (id == null || id.length() == 0) {
            id = pageUri.getLastPathSegment();
        }
        if (id == null || !id.matches("[A-Za-z0-9_-]{11}")) {
            throw fail("VIDEO_ID", "The YouTube URL does not contain a valid 11-character video ID.");
        }

        Log.i(TAG, "START host=" + host + " videoId=" + id);

        HttpURLConnection connection = null;
        String stage = "BUILD_REQUEST";
        try {
            String endpoint = WORKER + EXTRACT_PATH + URLEncoder.encode(id, "UTF-8");
            URL requestUrl = new URL(endpoint);

            stage = "CONNECT";
            connection = (HttpURLConnection) requestUrl.openConnection();
            connection.setRequestMethod("GET");
            connection.setConnectTimeout(15000);
            connection.setReadTimeout(45000);
            connection.setUseCaches(false);
            connection.setInstanceFollowRedirects(false);
            connection.setRequestProperty("Accept", "application/json");

            stage = "HTTP_STATUS";
            int status = connection.getResponseCode();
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
            String title = upstream.optString("title", id);
            videoInfo.put("title", title);
            videoInfo.put("thumbnailUrl", upstream.optString("thumbnailUrl", ""));
            videoInfo.put("durationInSecond", upstream.optLong("duration", 0));
            videoInfo.put("source", pageUrl);
            videoInfo.put("extractorType", "SnapDragonRailway");
            videoInfo.put("titleExtracted", !title.equals(id));
            videoInfo.put("formats", formats);
            videoInfo.put("allFormats", formats);

            Log.i(TAG, "SUCCESS videoId=" + id + " formats=" + formats.length());
            return videoInfo.toString();
        } catch (ExtractionFailure e) {
            throw e;
        } catch (Exception e) {
            Log.e(TAG, "FAIL stage=" + stage + " exception="
                    + e.getClass().getSimpleName() + " message=" + safeText(e.getMessage()), e);
            throw new ExtractionFailure("SnapDragon could not extract this video ("
                    + stage + "). Please retry or report this diagnostic code.", e);
        } finally {
            if (connection != null) connection.disconnect();
        }
    }

    private static boolean isYouTubeHost(String host) {
        return host.equals("youtube.com") || host.endsWith(".youtube.com")
                || host.equals("youtu.be") || host.endsWith(".youtu.be");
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
