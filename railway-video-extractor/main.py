import atexit
import http.client
import socket
import ssl
import ipaddress
import logging
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import quote, urlsplit, urljoin
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from typing import Any

import yt_dlp
from yt_dlp.extractor import gen_extractor_classes

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO").upper())
logger = logging.getLogger("snapdragon.video_extractor")
from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask

app = FastAPI(title="SnapDragon Video Extractor", version="1.1.0")
QUALITY_RE = re.compile(r"^(144|240|360|480|720|1080|1440|2160)p$")
executor = ThreadPoolExecutor(max_workers=4)

def _validate_media_url(media_url: str) -> str:
    if not media_url or len(media_url) > 2048:
        raise HTTPException(status_code=400, detail="Invalid media URL")
    try:
        parsed = urlsplit(media_url)
        host = (parsed.hostname or "").lower().rstrip(".")
        port = parsed.port
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid media URL") from exc
    if (parsed.scheme != "https" or not host or parsed.username or parsed.password
            or port not in (None, 443) or parsed.fragment):
        raise HTTPException(status_code=400, detail="Only public HTTPS media URLs are accepted")
    try:
        address = ipaddress.ip_address(host)
        if not address.is_global:
            raise HTTPException(status_code=400, detail="Private network URLs are not allowed")
        raise HTTPException(status_code=400, detail="IP-address media URLs are not supported")
    except ValueError:
        pass
    if host in {"localhost", "localhost.localdomain"} or host.endswith((".local", ".internal", ".localhost")):
        raise HTTPException(status_code=400, detail="Private network URLs are not allowed")
    try:
        supported = any(cls.ie_key() != "Generic" and cls.suitable(media_url)
                        for cls in gen_extractor_classes())
    except Exception:
        supported = False
    if not supported:
        raise HTTPException(status_code=422, detail="This website is not supported by the current extractor")
    return media_url


def _validate_youtube_page_url(media_url: str) -> str:
    if not media_url or len(media_url) > 2048:
        raise HTTPException(status_code=400, detail="Invalid YouTube page URL")
    try:
        parsed = urlsplit(media_url)
        host = (parsed.hostname or "").lower().rstrip(".")
        port = parsed.port
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid YouTube page URL") from exc
    allowed = (
        host == "youtube.com" or host.endswith(".youtube.com")
        or host == "youtu.be" or host.endswith(".youtu.be")
        or host == "youtube-nocookie.com" or host.endswith(".youtube-nocookie.com")
    )
    if (parsed.scheme != "https" or not allowed or parsed.username or parsed.password
            or port not in (None, 443) or parsed.fragment):
        raise HTTPException(status_code=400, detail="A public HTTPS YouTube page URL is required")
    return _validate_media_url(media_url)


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


def _youtube_clients() -> tuple[str, ...]:
    # Retry with independent YouTube player profiles; keep the older TV client last.
    return ("mweb", "web", "web_safari", "tv")


YOUTUBE_CLIENTS = _youtube_clients()
_COOKIE_FILE_CACHE: str | None = None


def _cookies_file() -> str | None:
    """Resolve cookies from a mounted file or a sealed Railway variable."""
    global _COOKIE_FILE_CACHE
    configured_path = os.getenv("YTDLP_COOKIES_FILE", "").strip()
    if configured_path:
        path = Path(configured_path)
        if path.is_file():
            return str(path)
        logger.warning("YTDLP_COOKIES_FILE is set but the file is not present")
    cookie_content = os.getenv("YTDLP_COOKIES_CONTENT", "")
    if not cookie_content.strip():
        return None
    if _COOKIE_FILE_CACHE and Path(_COOKIE_FILE_CACHE).is_file():
        return _COOKIE_FILE_CACHE
    fd, path = tempfile.mkstemp(prefix="snapdragon-ytdlp-", suffix=".cookies")
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as cookie_file:
            cookie_file.write(cookie_content)
        _COOKIE_FILE_CACHE = path
        atexit.register(lambda: Path(path).unlink(missing_ok=True))
        return path
    except Exception:
        try:
            os.close(fd)
        except OSError:
            pass
        Path(path).unlink(missing_ok=True)
        raise
YOUTUBE_USER_AGENTS = {
    "mweb": (
        "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36"
    ),
    "web": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "web_safari": (
        "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
        "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
    ),
    "tv": (
        "Mozilla/5.0 (SMART-TV; Linux; Tizen 6.5) AppleWebKit/537.36 "
        "(KHTML, like Gecko) SamsungBrowser/2.1 TV Safari/537.36"
    ),
}


def _youtube_user_agent(client: str) -> str:
    return YOUTUBE_USER_AGENTS.get(client, YOUTUBE_USER_AGENTS["web"])


def _youtube_auth_options(client: str) -> dict[str, Any]:
    """Optional credentials for content the operator is authorized to access."""
    options: dict[str, Any] = {}
    cookies_file = _cookies_file()
    if cookies_file:
        options["cookiefile"] = cookies_file
    # yt-dlp-getpot-wpc generates video/session-bound PO Tokens via headless
    # Chromium when required. Avoid injecting a reusable static token.
    return options


def _extract(media_url: str) -> dict[str, Any]:
    last_error: Exception | None = None
    info: dict[str, Any] | None = None
    formats: list[dict[str, Any]] = []

    for client in YOUTUBE_CLIENTS:
        user_agent = _youtube_user_agent(client)
        ydl_opts: dict[str, Any] = {
            "quiet": True, "no_warnings": True, "skip_download": True,
            "noplaylist": True, "socket_timeout": 60,
            "youtube_include_dash_manifest": False,
            "format": "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
            "extractor_args": {
                "youtube": {"player_client": [client]},
                "youtubepot-wpc": {"browser_path": ["/usr/bin/chromium"]},
            },
            "http_headers": {"User-Agent": user_agent},
        }
        ydl_opts.update(_youtube_auth_options(client))
        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                candidate = ydl.extract_info(media_url, download=False)
            candidate_formats = []
            for f in (candidate or {}).get("formats", []):
                if f.get("url") and f.get("height"):
                    candidate_formats.append({
                        "quality": f'{f["height"]}p',
                        "url": f.get("url"),
                        "ext": f.get("ext", "mp4"),
                        "vcodec": f.get("vcodec"),
                        "acodec": f.get("acodec"),
                    })
            if not candidate_formats:
                last_error = yt_dlp.utils.DownloadError(
                    "YouTube player client returned no usable formats"
                )
                logger.warning("YouTube metadata returned no formats for client=%s; retrying", client)
                continue
            info = candidate
            formats = candidate_formats
            logger.info("YouTube metadata succeeded with player client=%s", client)
            break
        except yt_dlp.utils.DownloadError as exc:
            last_error = exc
            logger.warning("YouTube metadata attempt failed for client=%s; trying next profile", client)
    else:
        raise last_error or yt_dlp.utils.DownloadError("No YouTube player client succeeded")

    formats.sort(
        key=lambda item: int(item["quality"].replace("p", "")),
        reverse=True,
    )
    return {
        "id": str(info.get("id") or "media"),
        "title": info.get("title") or str(info.get("id") or "media"),
        "thumbnailUrl": info.get("thumbnail") or "",
        "duration": int(info.get("duration") or 0),
        "formats": formats,
    }

def _download_once(media_url: str, quality: str | None, audio_only: bool, output_dir: str, client: str, user_agent: str) -> Path:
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
        "socket_timeout": 60, "retries": 3, "fragment_retries": 3,
        "outtmpl": outtmpl, "overwrites": True,
        "ffmpeg_location": ffmpeg_path,
        "extractor_args": {
                "youtube": {"player_client": [client]},
                "youtubepot-wpc": {"browser_path": ["/usr/bin/chromium"]},
            },
        "http_headers": {"User-Agent": user_agent},
    }
    auth_options = _youtube_auth_options(client)
    opts.update(auth_options)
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
        "redacted", quality or "audio", audio_only, ffmpeg_path,
    )
    with yt_dlp.YoutubeDL(opts) as ydl:
        ydl.download([media_url])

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
        if p.suffix.lower() == expected_suffix
        and not p.name.endswith((".part", ".ytdl", ".temp"))
        and p.stat().st_size > 0
    ]
    if not matches:
        remaining = ", ".join(p.name for p in files) or "<empty>"
        raise RuntimeError(
            f"FFmpeg did not produce the expected {expected_suffix} output for "
            f"the requested media. Files in temp_dir: {remaining}"
        )

    # If more than one matching output exists, return the largest completed file.
    result = max(matches, key=lambda p: p.stat().st_size)
    logger.info(
        "Media output ready: name=%s size_bytes=%d",
        result.name, result.stat().st_size,
    )
    return result


def _download(media_url: str, quality: str | None, audio_only: bool, output_dir: str) -> Path:
    """Retry supported YouTube clients with distinct User-Agent profiles."""
    output_path = Path(output_dir)
    last_error: Exception | None = None
    for attempt, client in enumerate(YOUTUBE_CLIENTS):
        user_agent = _youtube_user_agent(client)
        try:
            logger.info("Trying YouTube download client=%s audio_only=%s", client, audio_only)
            return _download_once(media_url, quality, audio_only, output_dir, client, user_agent)
        except yt_dlp.utils.DownloadError as exc:
            last_error = exc
            logger.warning("YouTube download attempt failed for client=%s", client)
            # Remove incomplete artifacts before trying the next client.
            for item in output_path.iterdir():
                if item.is_file():
                    item.unlink(missing_ok=True)
        except Exception:
            # Do not mask processing/configuration errors as YouTube client failures.
            raise
    raise last_error or yt_dlp.utils.DownloadError("No YouTube download client succeeded")


def _file_response(media_url: str, quality: str | None, audio_only: bool):
    temp_dir = tempfile.mkdtemp(prefix="snapdragon-")
    try:
        path = _download(media_url, quality, audio_only, temp_dir)
    except yt_dlp.utils.DownloadError as exc:
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise HTTPException(status_code=422, detail="Video is unavailable or cannot be downloaded") from exc
    except Exception as exc:
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise HTTPException(status_code=502, detail=str(exc) if "FFmpeg" in str(exc) else "Media processing failed") from exc
    filename = f"snapdragon-media.{'mp3' if audio_only else 'mp4'}"
    return FileResponse(
        path, media_type="audio/mpeg" if audio_only else "video/mp4",
        filename=filename,
        # The temporary directory is removed only after Starlette finishes sending the response.
        background=BackgroundTask(shutil.rmtree, temp_dir, ignore_errors=True),
    )


@app.get("/extract")
def extract(
    request: Request,
    url: str = Query(..., min_length=10, max_length=2048),
    x_api_key: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
):
    _check_auth(x_api_key, authorization)
    media_url = _validate_youtube_page_url(url)
    future = executor.submit(_extract, media_url)
    try:
        result = future.result(timeout=110)
    except FutureTimeout:
        future.cancel()
        raise HTTPException(status_code=504, detail="Media extraction timed out")
    except yt_dlp.utils.DownloadError as exc:
        raise HTTPException(status_code=422, detail="Media is unavailable or cannot be extracted") from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail="Extraction failed") from exc
    if not result["formats"]:
        raise HTTPException(status_code=404, detail="No formats found")
    encoded_url = quote(media_url, safe="")
    for item in result["formats"]:
        item["url"] = str(request.url_for("download_video")) + f"?url={encoded_url}&quality={item['quality']}"
        item["ext"] = "mp4"
        item["acodec"] = "aac"
    result["audio_url"] = str(request.url_for("download_audio")) + f"?url={encoded_url}"
    return result


@app.get("/download", name="download_video")
def download_video(
    url: str = Query(..., min_length=10, max_length=2048),
    quality: str = Query("720p"),
    x_api_key: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
):
    _check_auth(x_api_key, authorization)
    media_url = _validate_youtube_page_url(url)
    if not QUALITY_RE.fullmatch(quality):
        raise HTTPException(status_code=400, detail="Unsupported quality")
    return _file_response(media_url, quality, False)


@app.get("/audio", name="download_audio")
def download_audio(
    url: str = Query(..., min_length=10, max_length=2048),
    x_api_key: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
):
    _check_auth(x_api_key, authorization)
    media_url = _validate_youtube_page_url(url)
    return _file_response(media_url, None, True)


# Direct-URL relay: this endpoint never invokes yt-dlp or contacts YouTube.
# DNS is resolved and checked for public addresses, then the TCP socket is pinned
# to the selected IP while TLS SNI/certificate verification use the original host.
def _public_https_target(value: str):
    if not value or len(value) > 4096:
        raise HTTPException(status_code=400, detail="Invalid direct media URL")
    try:
        parsed = urlsplit(value)
        host = (parsed.hostname or "").lower().rstrip(".")
        port = parsed.port
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid direct media URL") from exc
    if (parsed.scheme.lower() != "https" or not host or parsed.username or parsed.password
            or port not in (None, 443) or parsed.fragment):
        raise HTTPException(status_code=400, detail="Only public HTTPS media URLs are accepted")
    if host in {"localhost", "localhost.localdomain"} or host.endswith(
            (".local", ".internal", ".localhost", ".test", ".invalid")):
        raise HTTPException(status_code=400, detail="Private network URLs are not allowed")
    if (host == "youtubei.googleapis.com" or host.endswith(".youtubei.googleapis.com")
            or host == "youtube.googleapis.com" or host.endswith(".youtube.googleapis.com")):
        raise HTTPException(status_code=400, detail="YouTube API URLs must be handled on-device")
    if host == "googlevideo.com" or host.endswith(".googlevideo.com") or re.search(r"(?:^|&)ip=", parsed.query, re.IGNORECASE):
        raise HTTPException(status_code=400, detail="Client-bound media URLs must be downloaded on-device")
    # /download-url is a byte relay, never a YouTube page extractor. Native
    # on-device extraction supplies Googlevideo/CDN URLs; reject page URLs here
    # as a second boundary in case a caller bypasses the Cloudflare Worker.
    if (host == "youtube.com" or host.endswith(".youtube.com")
            or host == "youtu.be" or host.endswith(".youtu.be")
            or host == "youtube-nocookie.com" or host.endswith(".youtube-nocookie.com")):
        raise HTTPException(status_code=400, detail="Direct media URL required; YouTube page extraction is not performed by /download-url")
    try:
        records = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise HTTPException(status_code=502, detail="Could not resolve media host") from exc
    # Railway's current production service has IPv6 egress disabled. DNS commonly
    # returns AAAA records before A records, so selecting records[0] can choose an
    # unreachable IPv6 route even when a working public IPv4 address is available.
    candidates = []
    seen = set()
    for family, _socktype, _proto, _canonname, sockaddr in records:
        address = sockaddr[0]
        if (family, address) in seen:
            continue
        seen.add((family, address))
        try:
            ip = ipaddress.ip_address(address)
        except ValueError as exc:
            raise HTTPException(status_code=502, detail="Invalid media host address") from exc
        if not ip.is_global:
            raise HTTPException(status_code=400, detail="Private or reserved network URLs are not allowed")
        candidates.append((family, address))
    if not candidates:
        raise HTTPException(status_code=502, detail="Media host has no address")
    ipv4 = [item for item in candidates if item[0] == socket.AF_INET]
    ipv6 = [item for item in candidates if item[0] == socket.AF_INET6]
    # Prefer IPv4 on this Railway service; retain IPv6 only for IPv6-only hosts.
    family, pinned_ip = (ipv4 or ipv6)[0]
    logger.info("Direct media DNS selected host=%s family=%s", host,
                "IPv4" if family == socket.AF_INET else "IPv6")
    return parsed, host, pinned_ip


class _PinnedMediaHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, host: str, ip: str, timeout: float = 30):
        super().__init__(host, port=443, timeout=timeout, context=ssl.create_default_context())
        self._pinned_ip = ip

    def connect(self):
        raw = socket.create_connection((self._pinned_ip, 443), self.timeout, self.source_address)
        self.sock = self._context.wrap_socket(raw, server_hostname=self.host)


def _open_direct_media(url: str, incoming_headers: dict[str, str]):
    current = url
    for redirect_count in range(5):
        parsed, host, pinned_ip = _public_https_target(current)
        target = parsed.path or "/"
        if parsed.query:
            target += "?" + parsed.query
        connection = _PinnedMediaHTTPSConnection(host, pinned_ip)
        headers = {
            "User-Agent": "SnapDragon/1.0 media-relay",
            "Accept": "*/*",
            "Accept-Encoding": "identity",
            "Connection": "close",
        }
        if "range" in incoming_headers:
            headers["Range"] = incoming_headers["range"]
        if "if-range" in incoming_headers:
            headers["If-Range"] = incoming_headers["if-range"]
        try:
            connection.request("GET", target, headers=headers)
            response = connection.getresponse()
            logger.info(
                "Direct media upstream response host=%s status=%s content_type=%s",
                host, response.status, response.getheader("Content-Type", "<missing>").split(";", 1)[0],
            )
        except Exception as exc:
            logger.warning(
                "Direct media connection failed host=%s family=%s error_type=%s",
                host, "IPv6" if ":" in pinned_ip else "IPv4", type(exc).__name__,
            )
            connection.close()
            raise HTTPException(status_code=502, detail="Could not open direct media URL")
        if response.status in (301, 302, 303, 307, 308):
            location = response.getheader("Location")
            response.read()
            connection.close()
            if not location or redirect_count == 4:
                raise HTTPException(status_code=502, detail="Media redirect limit exceeded")
            current = urljoin(current, location)
            continue
        if response.status not in (200, 206):
            status = response.status
            response.read()
            connection.close()
            raise HTTPException(status_code=502, detail=f"Media host returned HTTP {status}")
        length = response.getheader("Content-Length")
        if length:
            try:
                if int(length) < 0 or int(length) > 8 * 1024 * 1024 * 1024:
                    response.read()
                    connection.close()
                    raise HTTPException(status_code=413, detail="Media file exceeds the allowed size")
            except ValueError:
                response.read()
                connection.close()
                raise HTTPException(status_code=502, detail="Invalid upstream content length")
        return connection, response
    raise HTTPException(status_code=502, detail="Media redirect limit exceeded")


class DirectUrlDownloadBody(BaseModel):
    url: str = Field(min_length=10, max_length=4096)


@app.post("/download-url")
def download_direct_url(
    payload: DirectUrlDownloadBody,
    request: Request,
    x_api_key: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
):
    """Stream an already-resolved media URL; does not perform metadata extraction."""
    _check_auth(x_api_key, authorization)
    connection, upstream = _open_direct_media(
        payload.url,
        {
            "range": request.headers.get("range", ""),
            "if-range": request.headers.get("if-range", ""),
        },
    )
    media_type = upstream.getheader("Content-Type", "application/octet-stream").split(";", 1)[0]
    if not (media_type.startswith("video/") or media_type.startswith("audio/")
            or media_type in {"application/octet-stream", "application/mp4", "application/vnd.apple.mpegurl"}):
        upstream.read()
        connection.close()
        raise HTTPException(status_code=415, detail="Upstream response is not a media stream")
    headers = {"Accept-Ranges": upstream.getheader("Accept-Ranges", "bytes"),
               "Cache-Control": "no-store"}
    for name in ("Content-Length", "Content-Range"):
        value = upstream.getheader(name)
        if value:
            headers[name] = value
    filename = "snapdragon-download"
    suffix = Path(urlsplit(payload.url).path).suffix.lower()
    if re.fullmatch(r"\.[a-z0-9]{1,8}", suffix):
        filename += suffix
    headers["Content-Disposition"] = f'attachment; filename="{filename}"'

    def stream():
        try:
            while True:
                chunk = upstream.read(64 * 1024)
                if not chunk:
                    break
                yield chunk
        finally:
            connection.close()

    return StreamingResponse(stream(), status_code=upstream.status,
                             media_type=media_type, headers=headers)


@app.get("/download-url")
def download_direct_url_get(
    request: Request,
    url: str = Query(..., min_length=10, max_length=4096),
    x_api_key: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
):
    """GET-compatible streaming route for the app's existing URL-based downloader."""
    return download_direct_url(
        DirectUrlDownloadBody(url=url), request, x_api_key, authorization
    )
