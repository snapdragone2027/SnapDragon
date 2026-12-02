# SnapDragon Media API v2

This service replaces the old synchronous-only media processing flow with a SnapDragon-owned task contract. It is intended for publicly accessible, non-DRM media that the requester is authorized to download. It does not bypass DRM, paywalls, authentication, or access controls.

## Runtime configuration

Required:
- `EXTRACTOR_API_KEY`: server-side secret. The service returns HTTP 503 for protected endpoints if this is missing.
- `PORT`: supplied by the hosting platform; defaults to 8080.

Optional:
- `DOWNLOAD_WORKERS`: concurrent background jobs, clamped to 1–6 (default 3).

FFmpeg must be installed in the container. The repository Dockerfile already installs it.

## Authentication

Send either:
- `X-API-Key: <EXTRACTOR_API_KEY>`, or
- `Authorization: Bearer <EXTRACTOR_API_KEY>`.

Do not embed this secret in the Android APK. The Android client must call an authenticated SnapDragon-owned Cloudflare Worker/API gateway, which injects the secret server-side before forwarding requests to this service.

## Task API

### Create a video task

`POST /api/v1/tasks`

```json
{
  "video_id": "BaW_ngx0x0k",
  "mode": "video",
  "quality": "720p"
}
```

For MP3 use `"mode": "audio"`; the quality field is ignored for audio tasks.

Response: HTTP 202 with `task_id`, `status`, `stage`, `progress`, timestamps, and selected media options.

### Poll task state

`GET /api/v1/tasks/{task_id}`

The response includes:
- `status`: queued, extracting, downloading, processing, completed, failed, or cancelled
- `stage`: queued, extracting, downloading, merging, converting_mp3, completed, failed, or cancelled
- `progress`: 0–100
- `downloaded_bytes`, `total_bytes`, `speed`, `eta`
- `error` when a task fails
- `file_url` only when completed

### Cancel

`POST /api/v1/tasks/{task_id}/cancel`

Cancellation is cooperative and checked by the downloader progress hook. A task already completed cannot be cancelled.

### Retrieve completed output

`GET /api/v1/tasks/{task_id}/file`

Returns MP4 for video tasks or MP3 for audio tasks. The temporary output directory is removed after the response is sent. Download the file promptly after completion.

## Backward compatibility

The existing routes remain available:
- `GET /health`
- `GET /extract?id={youtube_video_id}`
- `GET /download?id={youtube_video_id}&quality=720p`
- `GET /audio?id={youtube_video_id}`

The legacy download routes still return a completed media file directly. New Android integration should use the task API through the Cloudflare gateway to expose progress and cancellation.

## Important deployment notes

- Task state is currently held in process memory. A service restart loses active task records and temporary outputs. Production multi-instance deployments should move task metadata and cancellation state to durable storage (for example, Cloudflare D1) and media artifacts to object storage.
- Temporary media files are local to the running instance and are deleted after the file response. Do not scale this service horizontally until task state and artifacts are externalized.
- Configure the API key in the hosting provider's secret/environment-variable settings. Never commit it to Git.
- The API key must be injected by the gateway, not distributed in the APK.
