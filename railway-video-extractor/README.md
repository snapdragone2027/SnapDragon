# SnapDragon Video Extractor

First-party extraction service used by the SnapDragon Worker. It does not call SnapTube services.

Endpoints:
- GET /health: public health check.
- POST /extract: returns title, thumbnail, duration and available direct formats.
- POST /download-url: returns the selected progressive video or audio URL.

Both POST routes require X-API-Key. The key is stored in Railway and forwarded by the SnapDragon Worker; it must never be embedded in the Android APK.

Request body:
    {"url":"https://www.youtube.com/watch?v=..."}

Optional download selection:
    {"url":"https://...","format_id":"137","audio_only":false}

The service returns direct HTTP(S) media URLs and format metadata. Some sources provide separate video and audio streams; those require a merge-capable download path and are explicitly reported as separate_streams_required rather than returning a broken single-track file.

YouTube PoToken:
The image installs yt-dlp, the bgutil yt-dlp PoToken provider plugin, Node.js 22, and the provider's local HTTP server. The YouTube extractor is configured to try mweb, web_safari, and android_vr clients with automatic PoToken fetching. A generated token does not guarantee that YouTube will accept a request from every hosting IP or for every video.

Local checks:
    python -m pip install -r requirements.txt
    pytest -q
    uvicorn main:app --host 0.0.0.0 --port 8080
