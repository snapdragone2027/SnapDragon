package com.snapdragon.extractor;

import android.net.Uri;
import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;

public final class RailwayVideoExtractor {
    private static final String WORKER = "https://snapdragon.bbtt77290.workers.dev";

    private RailwayVideoExtractor() {}

    public static String extract(String pageUrl) {
        String id = videoId(pageUrl);
        if (id == null) return null;

        HttpURLConnection connection = null;
        try {
            String endpoint = WORKER + "/api/app/video/extract?id="
                    + URLEncoder.encode(id, "UTF-8");
            connection = (HttpURLConnection) new URL(endpoint).openConnection();
            connection.setRequestMethod("GET");
            connection.setConnectTimeout(15000);
            connection.setReadTimeout(45000);
            connection.setUseCaches(false);
            connection.setInstanceFollowRedirects(false);
            connection.setRequestProperty("Accept", "application/json");
            int status = connection.getResponseCode();
            if (status != HttpURLConnection.HTTP_OK) return null;

            StringBuilder response = new StringBuilder();
            try (InputStream input = connection.getInputStream();
                 BufferedReader reader = new BufferedReader(new InputStreamReader(input, "UTF-8"))) {
                String line;
                while ((line = reader.readLine()) != null) response.append(line);
            }

            JSONObject upstream = new JSONObject(response.toString());
            JSONArray sourceFormats = upstream.optJSONArray("formats");
            JSONArray formats = new JSONArray();
            if (sourceFormats != null) {
                for (int i = 0; i < sourceFormats.length(); i++) {
                    JSONObject source = sourceFormats.optJSONObject(i);
                    if (source == null) continue;
                    String qualityLabel = source.optString("quality", "");
                    int height = parseHeight(qualityLabel);
                    String downloadUrl = source.optString("url", "");
                    if (height < 144 || height > 2160
                            || !downloadUrl.startsWith(WORKER + "/api/app/video/download?")) {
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

            String audioUrl = upstream.optString("audio_url", "");
            if (audioUrl.startsWith(WORKER + "/api/app/video/audio?")) {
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
            }
            if (formats.length() == 0) return null;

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
            return videoInfo.toString();
        } catch (Exception ignored) {
            return null;
        } finally {
            if (connection != null) connection.disconnect();
        }
    }

    private static int parseHeight(String quality) {
        if (quality == null || quality.length() < 2 || quality.charAt(quality.length() - 1) != 'p') {
            return -1;
        }
        try {
            return Integer.parseInt(quality.substring(0, quality.length() - 1));
        } catch (NumberFormatException ignored) {
            return -1;
        }
    }

    private static String videoId(String pageUrl) {
        if (pageUrl == null || pageUrl.length() == 0) return null;
        try {
            Uri uri = Uri.parse(pageUrl);
            String host = uri.getHost();
            if (host == null) return null;
            host = host.toLowerCase();
            if (!(host.equals("youtube.com") || host.endsWith(".youtube.com")
                    || host.equals("youtu.be") || host.endsWith(".youtu.be"))) {
                return null;
            }
            String id = uri.getQueryParameter("v");
            if (id == null || id.length() == 0) {
                id = uri.getLastPathSegment();
            }
            if (id == null || !id.matches("[A-Za-z0-9_-]{11}")) return null;
            return id;
        } catch (Exception ignored) {
            return null;
        }
    }
}
