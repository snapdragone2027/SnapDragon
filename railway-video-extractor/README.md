# SnapDragon Video Extractor

FastAPI service for extracting publicly accessible, non-DRM YouTube MP4 formats.

## Endpoints

- `GET /health` — health check.
- `GET /extract?id=VIDEO_ID` — returns direct MP4 formats for available 1080p, 720p and 360p qualities.

The ID must be an 11-character YouTube video ID. Arbitrary URLs are intentionally rejected.

## Run

```bash
pip install -r requirements.txt
uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000}
```

Set `EXTRACTOR_API_KEY` in Railway to require the `X-API-Key` header (or Bearer authorization). Returned media URLs are temporary and should be cached only briefly.


## YouTube authentication (optional)

For YouTube videos that require an authenticated session, configure one of these as a Railway secret:

- `YTDLP_COOKIES_CONTENT`: complete Netscape-format cookies.txt content. Store it as a sealed Railway variable; never commit it or paste it into source code. The service writes it to a private temporary file with owner-only permissions and removes it on shutdown.
- `YTDLP_COOKIES_FILE`: path to a cookies.txt file mounted into the service (for example, via a Railway Volume).
- `YTDLP_PO_TOKEN`: a current, video/session-compatible PO Token. When present, the extractor tries YouTube's `tv` player client first, then its existing client fallbacks. Static PO Tokens can expire; use a supported PO Token Provider for long-running production use.

Do not use `--cookies-from-browser` in this container: it has no interactive browser profile. Use an account authorized to access the content, and rotate/revoke cookies if exposed. Never share account passwords.
