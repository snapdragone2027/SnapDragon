# SnapDragon Video Extractor

FastAPI service used by the SnapDragon Cloudflare Worker.

## Endpoints

- `GET /health` — service health.
- `GET /download-url?url=<direct-media-url>` — streams an already-resolved HTTPS media URL. It does **not** invoke yt-dlp or perform YouTube metadata extraction. Supports byte-range requests and is the primary download relay used after the app's original on-device extractor selects a format.
- `POST /download-url` — same direct-media relay using a JSON `{"url":"..."}` body.
- `GET /extract?url=<media-page-url>` — optional multi-site yt-dlp fallback. It is not the primary SnapDragon customer download path.
- `GET /download` and `GET /audio` — legacy yt-dlp download/conversion fallback routes.

The direct relay accepts only public HTTPS media URLs, pins the connection to a validated public IP, preserves range headers, and rejects YouTube page URLs. The app must pass a resolved media CDN URL (for example, a Googlevideo URL) obtained by its original on-device extractor.

Set `EXTRACTOR_API_KEY` in Railway. The Cloudflare Worker supplies this secret as `X-API-Key`; never expose it in the APK or client request.

## Run

```bash
pip install -r requirements.txt
uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000}
```

## Optional YouTube fallback authentication

For the optional `/extract`, `/download`, and `/audio` fallback routes only, configure one of these Railway secrets:

- `YTDLP_COOKIES_CONTENT`: complete Netscape-format cookies.txt content. Store it as a sealed Railway variable; never commit it or paste it into source code. The service writes it to a private temporary file with owner-only permissions and removes it on shutdown.
- `YTDLP_COOKIES_FILE`: path to a cookies.txt file mounted into the service (for example, via a Railway Volume).

PO Tokens are generated automatically on demand by `yt-dlp-getpot-wpc`, which launches headless Chromium and uses YouTube's WebPoClient. No manually copied `YTDLP_PO_TOKEN` secret is required. The provider is experimental and YouTube may still block datacenter IPs even when a valid token is generated.

Do not use `--cookies-from-browser` in this container: it has no interactive browser profile. Use an account authorized to access the content, and rotate/revoke cookies if exposed. Never share account passwords.
