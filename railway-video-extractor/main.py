import os
import re
import tempfile
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from typing import Any

import yt_dlp
from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask

app = FastAPI(title="SnapDragon Video Extractor", version="1.1.0")
VIDEO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
QUALITY_RE = re.compile(r"^(144|240|360|480|720|1080|1440|2160)p$")
executor = ThreadPoolExecutor(max_workers=4)


@app.get("/health")
def health():
    return {"status": "ok", "service": "snapdragon-video-extractor", "ffmpeg": _ffmpeg_available()}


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
        "extractor_args": {"youtube": {"player_client": ["android"], "player_skip": ["webpage"]}},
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
                "quality": f'{f["height"]}p', "url": f.get("url"),
                "ext": f.get("ext", "mp4"), "vcodec": f.get("vcodec"),
                "acodec": f.get("acodec"),
            })
    formats.sort(key=lambda item: int(item["quality"].replace("p", "")), reverse=True)
    return {"id": video_id, "formats": formats}


def _download(video_id: str, quality: str | None, audio_only: bool, output_dir: str) -> Path:
    if not _ffmpeg_available():
        raise RuntimeError("FFmpeg is not installed on the extractor server")
    outtmpl = str(Path(output_dir) / "%(id)s.%(ext)s")
    opts: dict[str, Any] = {
        "quiet": True, "no_warnings": True, "noplaylist": True,
        "socket_timeout": 30, "retries": 3, "fragment_retries": 3,
        "outtmpl": outtmpl, "overwrites": True,
        "extractor_args": {"youtube": {"player_client": ["android"], "player_skip": ["webpage"]}},
        "http_headers": {
            "User-Agent": "com.google.android.youtube/17.36.4 (Linux; U; Android 12; GB) gzip"
        },
    }
    if audio_only:
        opts.update({
            "format": "bestaudio/best",
            "postprocessors": [{"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "192"}],
        })
    else:
        height = int(quality[:-1]) if quality else 720
        opts.update({
            "format": f"bestvideo[height<={height}][ext=mp4]+bestaudio[ext=m4a]/best[height<={height}][ext=mp4]/best",
            "merge_output_format": "mp4",
        })
    with yt_dlp.YoutubeDL(opts) as ydl:
        ydl.download([f"https://youtube.com/watch?v={video_id}"])
    suffix = ".mp3" if audio_only else ".mp4"
    matches = [p for p in Path(output_dir).glob(f"*{suffix}") if p.is_file()]
    if not matches:
        raise RuntimeError("FFmpeg did not produce the expected output file")
    return matches[0]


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
        background=BackgroundTask(__import__("shutil").rmtree, temp_dir, ignore_errors=True),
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
