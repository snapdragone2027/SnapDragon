from __future__ import annotations

import base64
import hmac
import ipaddress
import json
import mimetypes
import logging
import re
import os
import tempfile
import time
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlsplit

import yt_dlp
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from starlette.background import BackgroundTask

app = FastAPI(title="SnapDragon Video Extractor", version="1.0.0")
MAX_URL_LENGTH = 4096
API_KEY = os.getenv("EXTRACTOR_API_KEY", "")
POT_PROVIDER_URL = os.getenv("POT_PROVIDER_URL", "http://127.0.0.1:4416")
MAX_DOWNLOAD_BYTES = int(os.getenv("MAX_DOWNLOAD_BYTES", str(2 * 1024 * 1024 * 1024)))
DOWNLOAD_TOKEN_TTL = 86400
EXTRACTOR_DEBUG = os.getenv("EXTRACTOR_DEBUG", "false").lower() == "true"
logger = logging.getLogger("uvicorn.error")


class ExtractRequest(BaseModel):
    url: str = Field(min_length=8, max_length=MAX_URL_LENGTH)


class DownloadUrlRequest(ExtractRequest):
    format_id: str | None = Field(default=None, max_length=128)
    audio_only: bool = False
    audio_format: str = Field(default="mp3", pattern="^(mp3|m4a|opus)$")


def verify_api_key(x_api_key: str | None = Header(default=None, alias="X-API-Key")) -> None:
    if not API_KEY:
        raise HTTPException(status_code=503, detail="extractor_not_configured")
    if not x_api_key or not hmac.compare_digest(x_api_key, API_KEY):
        raise HTTPException(status_code=401, detail="unauthorized")


def validate_source_url(raw_url: str) -> str:
    if len(raw_url) > MAX_URL_LENGTH:
        raise HTTPException(status_code=413, detail="url_too_long")
    try:
        parsed = urlsplit(raw_url.strip())
        host = (parsed.hostname or "").lower().rstrip(".")
        if parsed.scheme not in {"http", "https"} or not host or not parsed.path:
            raise ValueError("invalid URL")
        if host in {"localhost", "metadata.google.internal"} or host.endswith((".localhost", ".local", ".internal")):
            raise ValueError("local host")
        try:
            address = ipaddress.ip_address(host)
            if not address.is_global:
                raise ValueError("non-public address")
        except ValueError as error:
            if "does not appear to be an IPv4 or IPv6 address" not in str(error):
                raise
        return raw_url.strip()
    except Exception:
        raise HTTPException(status_code=400, detail="invalid_or_non_public_url")


def ydl_options() -> dict[str, Any]:
    return {
        "quiet": not EXTRACTOR_DEBUG,
        "no_warnings": not EXTRACTOR_DEBUG,
        "verbose": EXTRACTOR_DEBUG,
        "noplaylist": True,
        "skip_download": True,
        "socket_timeout": 20,
        "retries": 1,
        "extractor_retries": 1,
        "fragment_retries": 1,
        "js_runtimes": {"node": {"path": "/usr/bin/node"}},
        "ignoreerrors": False,
        "extractor_args": {
            "youtube": {
                "player_client": ["mweb", "tv", "web_safari"],
            },
            "youtubepot-bgutilhttp": {
                "base_url": [POT_PROVIDER_URL],
            },
        },
    }


def extract_info(source_url: str) -> dict[str, Any]:
    try:
        with yt_dlp.YoutubeDL(ydl_options()) as downloader:
            info = downloader.extract_info(source_url, download=False)
            if not isinstance(info, dict):
                raise HTTPException(status_code=422, detail="unsupported_media")
            return info
    except HTTPException:
        raise
    except yt_dlp.utils.DownloadError as error:
        safe_message = re.sub(r"\?[^\s]+", "?[redacted]", str(error))[:500]
        logger.warning("yt-dlp extraction failed: %s", safe_message)
        raise HTTPException(status_code=422, detail="media_unavailable_or_extraction_blocked")
    except Exception as error:
        logger.exception("Unexpected yt-dlp extraction failure: %s", type(error).__name__)
        raise HTTPException(status_code=502, detail="extractor_upstream_error")


def public_format(item: dict[str, Any]) -> dict[str, Any] | None:
    media_url = item.get("url")
    if not isinstance(media_url, str) or not media_url.startswith(("https://", "http://")):
        return None
    if item.get("has_drm"):
        return None
    vcodec = item.get("vcodec") or "none"
    acodec = item.get("acodec") or "none"
    return {
        "format_id": str(item.get("format_id") or ""),
        "url": media_url,
        "ext": item.get("ext"),
        "mime_type": item.get("mime_type"),
        "format_note": item.get("format_note") or item.get("resolution"),
        "width": item.get("width"),
        "height": item.get("height"),
        "tbr": item.get("tbr"),
        "abr": item.get("abr"),
        "filesize": item.get("filesize") or item.get("filesize_approx"),
        "vcodec": vcodec,
        "acodec": acodec,
        "protocol": item.get("protocol"),
        "audio_only": vcodec == "none" and acodec != "none",
        "video_only": vcodec != "none" and acodec == "none",
        "progressive": vcodec != "none" and acodec != "none",
    }


def serialize_info(info: dict[str, Any]) -> dict[str, Any]:
    formats = [item for raw in (info.get("formats") or []) if (item := public_format(raw))]
    formats.sort(key=lambda item: (
        bool(item["progressive"]),
        int(item.get("height") or 0),
        float(item.get("tbr") or item.get("abr") or 0),
    ), reverse=True)
    return {
        "status": "ok",
        "id": str(info.get("id") or ""),
        "extractor": str(info.get("extractor_key") or info.get("extractor") or "yt-dlp"),
        "title": str(info.get("title") or "Video"),
        "thumbnail": info.get("thumbnail"),
        "duration": info.get("duration"),
        "webpage_url": info.get("webpage_url"),
        "formats": formats,
    }


def choose_format(formats: list[dict[str, Any]], request: DownloadUrlRequest) -> dict[str, Any]:
    if request.format_id:
        selected = next((item for item in formats if item["format_id"] == request.format_id), None)
        if selected is None:
            raise HTTPException(status_code=404, detail="format_not_found")
        if selected["audio_only"] and not request.audio_only:
            raise HTTPException(status_code=400, detail="audio_format_requires_audio_only")
        return selected
    if request.audio_only:
        candidates = [item for item in formats if item["audio_only"]]
        if not candidates:
            candidates = [item for item in formats if item["progressive"]]
    else:
        candidates = [item for item in formats if item["progressive"]]
        if not candidates:
            candidates = [item for item in formats if item["video_only"]]
    if not candidates:
        raise HTTPException(status_code=422, detail="no_compatible_format")
    return max(
        candidates,
        key=lambda item: (
            int(item.get("height") or 0),
            float(item.get("tbr") or item.get("abr") or 0),
            int(item.get("filesize") or 0),
        ),
    )


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def create_download_token(url: str, format_id: str | None, audio_only: bool, merge_audio: bool, audio_format: str, secret: str, now: int | None = None) -> str:
    payload = {
        "url": url,
        "format_id": format_id,
        "audio_only": audio_only,
        "merge_audio": merge_audio,
        "audio_format": audio_format,
        "exp": (now if now is not None else int(time.time())) + DOWNLOAD_TOKEN_TTL,
    }
    encoded = _b64url(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signature = _b64url(hmac.new(secret.encode("utf-8"), encoded.encode("ascii"), "sha256").digest())
    return encoded + "." + signature


def read_download_token(token: str, secret: str, now: int | None = None) -> dict[str, Any]:
    try:
        encoded, signature = token.split(".", 1)
        expected = _b64url(hmac.new(secret.encode("utf-8"), encoded.encode("ascii"), "sha256").digest())
        if not hmac.compare_digest(signature, expected):
            raise ValueError("bad signature")
        payload = json.loads(base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4)))
        if int(payload.get("exp", 0)) < (now if now is not None else int(time.time())):
            raise ValueError("expired")
        payload["url"] = validate_source_url(str(payload["url"]))
        return payload
    except Exception:
        raise HTTPException(status_code=401, detail="invalid_or_expired_download_token")


def download_options(payload: dict[str, Any], output_template: str) -> dict[str, Any]:
    options = ydl_options()
    options.update({
        "skip_download": False,
        "outtmpl": output_template,
        "max_filesize": MAX_DOWNLOAD_BYTES,
        "merge_output_format": "mp4",
        "format": "bestaudio/best" if payload.get("audio_only") else "bestvideo+bestaudio/best",
    })
    format_id = payload.get("format_id")
    if format_id:
        # yt-dlp merges the chosen video-only format with the best compatible audio.
        options["format"] = str(format_id) if payload.get("audio_only") or not payload.get("merge_audio") else f"{format_id}+bestaudio/best"
    if payload.get("audio_only"):
        options["postprocessors"] = [{
            "key": "FFmpegExtractAudio",
            "preferredcodec": payload.get("audio_format", "mp3"),
            "preferredquality": "192",
        }]
    return options


@app.get("/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "service": "snapdragon-video-extractor",
        "extractor": "yt-dlp",
        "po_token_provider_configured": bool(POT_PROVIDER_URL),
        "debug": EXTRACTOR_DEBUG,
    }


@app.post("/extract", dependencies=[Depends(verify_api_key)])
def extract(request: ExtractRequest) -> dict[str, Any]:
    source_url = validate_source_url(request.url)
    info = extract_info(source_url)
    result = serialize_info(info)
    if not result["formats"]:
        raise HTTPException(status_code=422, detail="no_direct_formats_available")
    return result


@app.post("/download-url", dependencies=[Depends(verify_api_key)])
def download_url(request: DownloadUrlRequest) -> dict[str, Any]:
    source_url = validate_source_url(request.url)
    info = extract_info(source_url)
    result = serialize_info(info)
    selected = choose_format(result["formats"], request)
    token = create_download_token(source_url, selected["format_id"], request.audio_only, selected["video_only"], request.audio_format, API_KEY)
    return {
        "status": "ok",
        "title": result["title"],
        "id": result["id"],
        "format": selected,
        "download_url": "/api/app/video/download?token=" + quote(token, safe=""),
        "expires_in": DOWNLOAD_TOKEN_TTL,
    }


@app.get("/download", dependencies=[Depends(verify_api_key)])
def download(request: Request, token: str = Query(min_length=16, max_length=8192)) -> StreamingResponse:
    payload = read_download_token(token, API_KEY)
    temporary = tempfile.TemporaryDirectory(prefix="snapdragon-video-")
    output_template = str(Path(temporary.name) / "%(title).80B.%(ext)s")
    try:
        with yt_dlp.YoutubeDL(download_options(payload, output_template)) as downloader:
            downloader.download([payload["url"]])
        files = [path for path in Path(temporary.name).iterdir() if path.is_file()]
        if not files:
            raise HTTPException(status_code=502, detail="download_output_missing")
        output = max(files, key=lambda path: path.stat().st_mtime)
        size = output.stat().st_size
        if size > MAX_DOWNLOAD_BYTES:
            raise HTTPException(status_code=413, detail="download_too_large")
        start, end, status_code = 0, size - 1, 200
        range_header = request.headers.get("range")
        if range_header:
            try:
                unit, spec = range_header.split("=", 1)
                if unit.strip().lower() != "bytes" or "," in spec:
                    raise ValueError("unsupported range")
                left, right = spec.split("-", 1)
                if not left:
                    suffix = int(right)
                    if suffix <= 0:
                        raise ValueError("invalid suffix")
                    start = max(0, size - suffix)
                    end = size - 1
                else:
                    start = int(left)
                    end = int(right) if right else size - 1
                if start < 0 or start >= size or end < start:
                    raise ValueError("range outside file")
                end = min(end, size - 1)
                status_code = 206
            except Exception:
                temporary.cleanup()
                raise HTTPException(
                    status_code=416,
                    detail="range_not_satisfiable",
                    headers={"Content-Range": f"bytes */{size}"},
                )
        media_type = mimetypes.guess_type(output.name)[0] or "application/octet-stream"
        headers = {
            "Content-Disposition": "attachment; filename*=UTF-8''" + quote(output.name),
            "Content-Length": str(end - start + 1),
            "Accept-Ranges": "bytes",
            "Cache-Control": "no-store",
        }
        if status_code == 206:
            headers["Content-Range"] = f"bytes {start}-{end}/{size}"

        def stream_file():
            with output.open("rb") as source:
                source.seek(start)
                remaining = end - start + 1
                while remaining > 0:
                    chunk = source.read(min(1024 * 1024, remaining))
                    if not chunk:
                        break
                    remaining -= len(chunk)
                    yield chunk

        return StreamingResponse(
            stream_file(),
            status_code=status_code,
            media_type=media_type,
            headers=headers,
            background=BackgroundTask(temporary.cleanup),
        )
    except HTTPException:
        temporary.cleanup()
        raise
    except yt_dlp.utils.DownloadError as error:
        logger.warning("yt-dlp download failed: %s", str(error)[:500])
        temporary.cleanup()
        raise HTTPException(status_code=502, detail="download_failed_or_source_blocked")
    except Exception as error:
        logger.exception("Unexpected download failure: %s", type(error).__name__)
        temporary.cleanup()
        raise HTTPException(status_code=502, detail="download_processing_failed")
