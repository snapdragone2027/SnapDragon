import logging
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from typing import Any

import yt_dlp

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO").upper())
logger = logging.getLogger("snapdragon.video_extractor")
from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask

app = FastAPI(title="SnapDragon Video Extractor", version="1.1.0")
VIDEO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
QUALITY_RE = re.compile(r"^(144|240|360|480|720|1080|1440|2160)p$")
executor = ThreadPoolExecutor(max_workers=4)


@app.get("/health")
def health():
    return {
        "status": "ok",
        "service": "snapdragon-video-extractor",
        "ffmpeg": _ffmpeg_available(),
        "yt_dlp_version": yt_dlp.version.__version__,
        "javascript_runtime": shutil.which("deno") is not None,
    }


def _ffmpeg_available() -> bool:
    from shutil import which
    return which("ffmpeg") is not None


def _check_auth(x_api_key: str | None, authorization: str | None) -> None:
    expected = os.getenv("EXTRACTOR_API_KEY")
    if expected:
        supplied = x_api_key or (
            authorization.removeprefix("Bearer ").strip() if authorization else ""
        )
        if supplied != expected:
            raise HTTPException(status_code=401, detail="Unauthorized")


def _extract(video_id: str) -> dict[str, Any]:
    ydl_opts = {
        "quiet": True, "no_warnings": True, "skip_download": True,
        "noplaylist": True, "socket_timeout": 20,
        "youtube_include_dash_manifest": False,
        "format": "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
        "extractor_args": {"youtube": {"player_client": ["default"]}},
        "http_headers": {
            "User-Agent": "com.google.android.youtube/17.36.4 (Linux; U; Android 12; GB) gzip"
        },
    }
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(f"https://youtube.com/watch?v={video_id}", download=False)

    formats = []
    for f in info.get("formats", []):
        if f.get("url") and f.get("height"):
            formats.append({
                "quality": f'{f["height"]}p',
                "url": f.get("url"),
                "ext": f.get("ext", "mp4"),
                "vcodec": f.get("vcodec"),
                "acodec": f.get("acodec"),
            })
    formats.sort(
        key=lambda item: int(item["quality"].replace("p", "")),
        reverse=True,
    )
    return {
        "id": video_id,
        "title": info.get("title") or video_id,
        "thumbnailUrl": info.get("thumbnail") or "",
        "duration": int(info.get("duration") or 0),
        "formats": formats,
    }


def _download(video_id: str, quality: str | None, audio_only: bool, output_dir: str) -> Path:
    ffmpeg_path = shutil.which("ffmpeg")
    if not ffmpeg_path:
        raise RuntimeError("FFmpeg is not installed on the extractor server")

    # Confirm that the binary can actually start; finding it on PATH alone is not sufficient.
    try:
        ffmpeg_check = subprocess.run(
            [ffmpeg_path, "-version"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError(f"FFmpeg could not be started: {exc}") from exc
    if ffmpeg_check.returncode != 0:
        raise RuntimeError(
            f"FFmpeg version check failed with exit code {ffmpeg_check.returncode}"
        )

    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    # yt-dlp chooses the source extension, then FFmpeg remuxes the final video to MP4.
    outtmpl = str(output_path / "%(id)s.%(ext)s")
    opts: dict[str, Any] = {
        "quiet": True, "no_warnings": True, "noplaylist": True,
        "socket_timeout": 30, "retries": 3, "fragment_retries": 3,
        "outtmpl": outtmpl, "overwrites": True,
        "ffmpeg_location": ffmpeg_path,
        "extractor_args": {"youtube": {"player_client": ["default"]}},
        "http_headers": {
            "User-Agent": "com.google.android.youtube/17.36.4 (Linux; U; Android 12; GB) gzip"
        },
    }
    if audio_only:
        opts.update({
            "format": "bestaudio/best",
            "postprocessors": [{
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "192",
            }],
        })
        expected_suffix = ".mp3"
    else:
        height = int(quality[:-1]) if quality else 720
        opts.update({
            "format": (
                f"bestvideo[height<={height}][ext=mp4]+bestaudio[ext=m4a]"
                f"/best[height<={height}][ext=mp4]/best[height<={height}]"
            ),
            "merge_output_format": "mp4",
            # Also remux single-file/fallback formats, not only split A/V downloads.
            "remuxvideo": "mp4",
        })
        expected_suffix = ".mp4"

    logger.info(
        "Starting media download: video_id=%s quality=%s audio_only=%s ffmpeg=%s",
        video_id, quality or "audio", audio_only, ffmpeg_path,
    )
    with yt_dlp.YoutubeDL(opts) as ydl:
        ydl.download([f"https://youtube.com/watch?v={video_id}"])

    # Log names and sizes only; do not log media URLs or request credentials.
    files = sorted((p for p in output_path.iterdir() if p.is_file()), key=lambda p: p.name)
    inventory = [
        {"name": p.name, "size_bytes": p.stat().st_size}
        for p in files
    ]
    logger.info("Files present after yt-dlp/FFmpeg processing: %s", inventory)

    # Match the requested video ID and final extension instead of assuming a broad *.mp4 glob.
    matches = [
        p for p in files
        if p.name.startswith(f"{video_id}.")
        and p.suffix.lower() == expected_suffix
        and not p.name.endswith((".part", ".ytdl", ".temp"))
        and p.stat().st_size > 0
    ]
    if not matches:
        remaining = ", ".join(p.name for p in files) or "<empty>"
        raise RuntimeError(
            f"FFmpeg did not produce the expected {expected_suffix} output for "
            f"{video_id}. Files in temp_dir: {remaining}"
        )

    # If more than one matching output exists, return the largest completed file.
    result = max(matches, key=lambda p: p.stat().st_size)
    logger.info(
        "Media output ready: name=%s size_bytes=%d",
        result.name, result.stat().st_size,
    )
    return result


def _file_response(video_id: str, quality: str | None, audio_only: bool):
    temp_dir = tempfile.mkdtemp(prefix="snapdragon-")
    try:
        path = _download(video_id, quality, audio_only, temp_dir)
    except yt_dlp.utils.DownloadError as exc:
        import shutil
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise HTTPException(status_code=422, detail="Video is unavailable or cannot be downloaded") from exc
    except Exception as exc:
        import shutil
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise HTTPException(status_code=502, detail=str(exc) if "FFmpeg" in str(exc) else "Media processing failed") from exc
    filename = f"snapdragon-{video_id}.{'mp3' if audio_only else 'mp4'}"
    return FileResponse(
        path, media_type="audio/mpeg" if audio_only else "video/mp4",
        filename=filename,
        # The temporary directory is removed only after Starlette finishes sending the response.
        background=BackgroundTask(shutil.rmtree, temp_dir, ignore_errors=True),
    )


@app.get("/extract")
def extract(
    request: Request,
    id: str = Query(..., min_length=11, max_length=11),
    x_api_key: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
):
    _check_auth(x_api_key, authorization)
    if not VIDEO_ID_RE.fullmatch(id):
        raise HTTPException(status_code=400, detail="id must be an 11-character YouTube video ID")
    future = executor.submit(_extract, id)
    try:
        result = future.result(timeout=25)
    except FutureTimeout:
        future.cancel()
        raise HTTPException(status_code=504, detail="Video extraction timed out")
    except yt_dlp.utils.DownloadError as exc:
        raise HTTPException(status_code=422, detail="Video is unavailable or cannot be extracted") from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail="Extraction failed") from exc
    if not result["formats"]:
        raise HTTPException(status_code=404, detail="No formats found")
    # Return server-side processing URLs so split video/audio streams are merged before the client receives them.
    for item in result["formats"]:
        item["url"] = str(request.url_for("download_video")) + f"?id={id}&quality={item['quality']}"
        item["ext"] = "mp4"
        item["acodec"] = "aac"
    result["audio_url"] = str(request.url_for("download_audio")) + f"?id={id}"
    return result


@app.get("/download", name="download_video")
def download_video(
    id: str = Query(..., min_length=11, max_length=11),
    quality: str = Query("720p"),
    x_api_key: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
):
    _check_auth(x_api_key, authorization)
    if not VIDEO_ID_RE.fullmatch(id):
        raise HTTPException(status_code=400, detail="Invalid video ID")
    if not QUALITY_RE.fullmatch(quality):
        raise HTTPException(status_code=400, detail="Unsupported quality")
    return _file_response(id, quality, False)


@app.get("/audio", name="download_audio")
def download_audio(
    id: str = Query(..., min_length=11, max_length=11),
    x_api_key: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
):
    _check_auth(x_api_key, authorization)
    if not VIDEO_ID_RE.fullmatch(id):
        raise HTTPException(status_code=400, detail="Invalid video ID")
    return _file_response(id, None, True)
