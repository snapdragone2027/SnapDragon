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
