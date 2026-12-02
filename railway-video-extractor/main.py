from __future__ import annotations

import os
import re
import shutil
import tempfile
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yt_dlp
from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from starlette.background import BackgroundTask

APP_VERSION = "2.0.0"
VIDEO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
QUALITY_RE = re.compile(r"^(144|240|360|480|720|1080|1440|2160)p$")
MAX_WORKERS = max(1, min(int(os.getenv("DOWNLOAD_WORKERS", "3")), 6))

app = FastAPI(
    title="SnapDragon Media Service",
    version=APP_VERSION,
    description="SnapDragon-owned extraction, download, muxing and audio conversion API.",
)
executor = ThreadPoolExecutor(max_workers=MAX_WORKERS, thread_name_prefix="snapdragon-media")
_tasks: dict[str, dict[str, Any]] = {}
_tasks_lock = threading.RLock()


class CreateTask(BaseModel):
    video_id: str = Field(min_length=11, max_length=11)
    mode: str = Field(default="video", pattern="^(video|audio)$")
    quality: str = Field(default="720p", pattern="^(144|240|360|480|720|1080|1440|2160)p$")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None


def _check_auth(x_api_key: str | None, authorization: str | None) -> None:
    expected = os.getenv("EXTRACTOR_API_KEY", "").strip()
    if not expected:
        raise HTTPException(status_code=503, detail="Media service API key is not configured")
    supplied = x_api_key or (
        authorization.removeprefix("Bearer ").strip() if authorization else ""
    )
    if not supplied or supplied != expected:
        raise HTTPException(status_code=401, detail="Unauthorized")


def _validate_video_id(video_id: str) -> None:
    if not VIDEO_ID_RE.fullmatch(video_id):
        raise HTTPException(status_code=400, detail="video_id must be an 11-character YouTube ID")


def _base_ydl_options() -> dict[str, Any]:
    return {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "socket_timeout": 30,
        "retries": 3,
        "fragment_retries": 3,
        "extractor_args": {"youtube": {"player_client": ["android"], "player_skip": ["webpage"]}},
    }


def _extract(video_id: str) -> dict[str, Any]:
    options = _base_ydl_options()
    options.update({"skip_download": True, "extract_flat": False})
    with yt_dlp.YoutubeDL(options) as ydl:
        info = ydl.extract_info(f"https://www.youtube.com/watch?v={video_id}", download=False)

    formats: dict[str, dict[str, Any]] = {}
    for item in info.get("formats", []):
        height = item.get("height")
        if not height or not item.get("url"):
            continue
        quality = f"{height}p"
        current = formats.get(quality)
        candidate = {
            "quality": quality,
            "height": int(height),
            "ext": item.get("ext") or "unknown",
            "has_video": item.get("vcodec") not in (None, "none"),
            "has_audio": item.get("acodec") not in (None, "none"),
            "filesize": item.get("filesize") or item.get("filesize_approx"),
            "fps": item.get("fps"),
            "format_note": item.get("format_note"),
        }
        if current is None or (candidate["has_audio"] and not current["has_audio"]):
            formats[quality] = candidate

    ordered = sorted(
        formats.values(),
        key=lambda item: int(item["quality"][:-1]),
        reverse=True,
    )
    # These are the actual heights exposed by the source, not a hard-coded
    # list. The app can show every available resolution and avoid offering
    # a quality that the source does not provide.
    quality_options = [
        {
            "quality": item["quality"],
            "height": item["height"],
            "label": item["quality"],
            "has_audio": item["has_audio"],
            "filesize": item["filesize"],
        }
        for item in ordered
        if item["has_video"]
    ]
    return {
        "id": video_id,
        "title": info.get("title") or video_id,
        "duration": info.get("duration"),
        "thumbnail": info.get("thumbnail"),
        "formats": ordered,
        "quality_options": quality_options,
        "audio_available": any(
            f.get("acodec") not in (None, "none") for f in info.get("formats", [])
        ),
    }


def _set_task(task_id: str, **changes: Any) -> None:
    with _tasks_lock:
        task = _tasks.get(task_id)
        if task is not None:
            task.update(changes)
            task["updated_at"] = _now()


def _progress_hook(task_id: str):
    def hook(data: dict[str, Any]) -> None:
        with _tasks_lock:
            task = _tasks.get(task_id)
            if task is None:
                return
            if task.get("cancel_requested"):
                raise yt_dlp.utils.DownloadError("SnapDragon task cancelled")
            status = data.get("status")
            if status == "downloading":
                total = data.get("total_bytes") or data.get("total_bytes_estimate")
                downloaded = data.get("downloaded_bytes") or 0
                percent = round(downloaded * 100 / total, 1) if total else task.get("progress", 0)
                task.update({
                    "status": "downloading",
                    "stage": "downloading",
                    "progress": min(99.0, percent),
                    "downloaded_bytes": downloaded,
                    "total_bytes": total,
                    "speed": data.get("speed"),
                    "eta": data.get("eta"),
                    "updated_at": _now(),
                })
            elif status == "finished":
                task.update({
                    "status": "processing",
                    "stage": "merging" if task.get("mode") == "video" else "converting_mp3",
                    "progress": 99.0,
                    "updated_at": _now(),
                })
    return hook


def _run_task(task_id: str) -> None:
    with _tasks_lock:
        task = _tasks.get(task_id)
        if task is None:
            return
        video_id = task["video_id"]
        mode = task["mode"]
        quality = task["quality"]
        output_dir = task["output_dir"]

    if not _ffmpeg_available():
        _set_task(task_id, status="failed", stage="failed", error="FFmpeg is not installed")
        return

    output_template = str(Path(output_dir) / "%(id)s.%(ext)s")
    options = _base_ydl_options()
    options.update({
        "outtmpl": output_template,
        "overwrites": True,
        "continuedl": True,
        "progress_hooks": [_progress_hook(task_id)],
    })

    if mode == "audio":
        options.update({
            "format": "bestaudio/best",
            "postprocessors": [{
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "192",
            }],
        })
        expected_suffix = ".mp3"
    else:
        height = int(quality[:-1])
        options.update({
            # Prefer native MP4/M4A streams, then accept other separate
            # video/audio codecs and let FFmpeg mux them, then fall back to
            # a single combined stream. This preserves high resolutions
            # such as 720p/1080p/1440p/2160p when the source splits audio.
            "format": (
                f"bestvideo[height<={height}][ext=mp4]+bestaudio[ext=m4a]/"
                f"bestvideo[height<={height}]+bestaudio/"
                f"best[height<={height}]/best"
            ),
            "merge_output_format": "mp4",
        })
        expected_suffix = ".mp4"

    try:
        _set_task(task_id, status="extracting", stage="extracting", progress=0.0)
        with yt_dlp.YoutubeDL(options) as ydl:
            ydl.download([f"https://www.youtube.com/watch?v={video_id}"])

        matches = [
            path for path in Path(output_dir).rglob(f"*{expected_suffix}")
            if path.is_file() and path.stat().st_size > 0
        ]
        if not matches:
            raise RuntimeError(f"Media processor did not produce {expected_suffix}")
        result = max(matches, key=lambda path: path.stat().st_mtime)

        with _tasks_lock:
            current = _tasks.get(task_id)
            if current and current.get("cancel_requested"):
                raise yt_dlp.utils.DownloadError("SnapDragon task cancelled")

        _set_task(
            task_id,
            status="completed",
            stage="completed",
            progress=100.0,
            output_path=str(result),
            filename=f"SnapDragon-{video_id}{expected_suffix}",
            mime_type="audio/mpeg" if mode == "audio" else "video/mp4",
            error=None,
        )
    except yt_dlp.utils.DownloadError as exc:
        with _tasks_lock:
            current = _tasks.get(task_id, {})
            cancelled = bool(current.get("cancel_requested"))
        _set_task(
            task_id,
            status="cancelled" if cancelled else "failed",
            stage="cancelled" if cancelled else "failed",
            error="Task cancelled" if cancelled else "Media source unavailable or download failed",
        )
    except Exception:
        _set_task(
            task_id,
            status="failed",
            stage="failed",
            error="Media processing failed; retry the task",
        )


def _public_task(task: dict[str, Any], request: Request | None = None) -> dict[str, Any]:
    result = {
        key: value for key, value in task.items()
        if key not in {"output_dir", "output_path", "cancel_requested", "future"}
    }
    if task.get("status") == "completed" and request is not None:
        result["file_url"] = str(request.url_for("get_task_file", task_id=task["task_id"]))
    return result


@app.get("/health")
def health():
    return {
        "status": "ok",
        "service": "snapdragon-media",
        "version": APP_VERSION,
        "ffmpeg": _ffmpeg_available(),
        "api_key_configured": bool(os.getenv("EXTRACTOR_API_KEY", "").strip()),
        "workers": MAX_WORKERS,
    }


@app.post("/api/v1/tasks", status_code=202)
def create_task(
    body: CreateTask,
    request: Request,
    x_api_key: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
):
    _check_auth(x_api_key, authorization)
    _validate_video_id(body.video_id)
    task_id = uuid.uuid4().hex
    output_dir = tempfile.mkdtemp(prefix=f"snapdragon-{task_id[:8]}-")
    task = {
        "task_id": task_id,
        "video_id": body.video_id,
        "mode": body.mode,
        "quality": body.quality if body.mode == "video" else "audio",
        "status": "queued",
        "stage": "queued",
        "progress": 0.0,
        "downloaded_bytes": 0,
        "total_bytes": None,
        "speed": None,
        "eta": None,
        "filename": None,
        "mime_type": None,
        "error": None,
        "cancel_requested": False,
        "output_dir": output_dir,
        "output_path": None,
        "created_at": _now(),
        "updated_at": _now(),
    }
    with _tasks_lock:
        _tasks[task_id] = task
    future = executor.submit(_run_task, task_id)
    _set_task(task_id, future=future)
    return _public_task(task, request)


@app.get("/api/v1/tasks/{task_id}")
def get_task(
    task_id: str,
    request: Request,
    x_api_key: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
):
    _check_auth(x_api_key, authorization)
    with _tasks_lock:
        task = _tasks.get(task_id)
        if task is None:
            raise HTTPException(status_code=404, detail="Task not found")
        snapshot = dict(task)
    return _public_task(snapshot, request)


@app.post("/api/v1/tasks/{task_id}/cancel")
def cancel_task(
    task_id: str,
    x_api_key: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
):
    _check_auth(x_api_key, authorization)
    with _tasks_lock:
        task = _tasks.get(task_id)
        if task is None:
            raise HTTPException(status_code=404, detail="Task not found")
        if task["status"] in {"completed", "failed", "cancelled"}:
            return {"task_id": task_id, "status": task["status"]}
        task["cancel_requested"] = True
        task["updated_at"] = _now()
        if task["status"] == "queued":
            future = task.get("future")
            if future and future.cancel():
                task.update({"status": "cancelled", "stage": "cancelled", "error": "Task cancelled"})
    return {"task_id": task_id, "status": "cancelling"}


@app.get("/api/v1/tasks/{task_id}/file", name="get_task_file")
def get_task_file(
    task_id: str,
    x_api_key: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
):
    _check_auth(x_api_key, authorization)
    with _tasks_lock:
        task = _tasks.get(task_id)
        if task is None:
            raise HTTPException(status_code=404, detail="Task not found")
        if task["status"] != "completed" or not task.get("output_path"):
            raise HTTPException(status_code=409, detail="Task output is not ready")
        path = Path(task["output_path"])
        if not path.is_file():
            raise HTTPException(status_code=410, detail="Task output has expired")
        filename = task["filename"]
        media_type = task["mime_type"]
        output_dir = task["output_dir"]
    return FileResponse(
        str(path),
        media_type=media_type,
        filename=filename,
        background=BackgroundTask(shutil.rmtree, output_dir, ignore_errors=True),
    )


def _legacy_file_response(video_id: str, quality: str | None, audio_only: bool):
    task_id = uuid.uuid4().hex
    output_dir = tempfile.mkdtemp(prefix=f"snapdragon-legacy-{task_id[:8]}-")
    task = {
        "task_id": task_id, "video_id": video_id,
        "mode": "audio" if audio_only else "video",
        "quality": quality or "audio", "status": "queued",
        "stage": "queued", "progress": 0.0, "cancel_requested": False,
        "output_dir": output_dir, "output_path": None,
        "created_at": _now(), "updated_at": _now(),
    }
    with _tasks_lock:
        _tasks[task_id] = task
    _run_task_legacy(task_id)
    with _tasks_lock:
        finished = dict(_tasks[task_id])
    if finished.get("status") != "completed":
        shutil.rmtree(output_dir, ignore_errors=True)
        raise HTTPException(status_code=502, detail=finished.get("error") or "Media processing failed")
    return FileResponse(
        finished["output_path"],
        media_type="audio/mpeg" if audio_only else "video/mp4",
        filename=f"SnapDragon-{video_id}.{'mp3' if audio_only else 'mp4'}",
        background=BackgroundTask(shutil.rmtree, output_dir, ignore_errors=True),
    )


def _run_task_legacy(task_id: str) -> None:
    _run_task(task_id)


@app.get("/extract")
def extract(
    request: Request,
    id: str = Query(..., min_length=11, max_length=11),
    x_api_key: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
):
    _check_auth(x_api_key, authorization)
    _validate_video_id(id)
    try:
        result = _extract(id)
    except yt_dlp.utils.DownloadError as exc:
        raise HTTPException(status_code=422, detail="Video is unavailable or cannot be extracted") from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail="Extraction failed") from exc
    if not result["formats"]:
        raise HTTPException(status_code=404, detail="No formats found")
    for item in result["formats"]:
        item["url"] = str(request.url_for("download_video")) + f"?id={id}&quality={item['quality']}"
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
    _validate_video_id(id)
    if not QUALITY_RE.fullmatch(quality):
        raise HTTPException(status_code=400, detail="Unsupported quality")
    return _legacy_file_response(id, quality, False)


@app.get("/audio", name="download_audio")
def download_audio(
    id: str = Query(..., min_length=11, max_length=11),
    x_api_key: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
):
    _check_auth(x_api_key, authorization)
    _validate_video_id(id)
    return _legacy_file_response(id, None, True)
