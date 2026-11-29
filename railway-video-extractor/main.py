import os
import re
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from typing import Any

import yt_dlp
from fastapi import FastAPI, Header, HTTPException, Query

app = FastAPI(title="SnapDragon Video Extractor", version="1.0.0")
VIDEO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
executor = ThreadPoolExecutor(max_workers=4)


@app.get("/health")
def health():
    return {"status": "ok", "service": "snapdragon-video-extractor"}


def _extract(video_id: str) -> dict[str, Any]:
    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "noplaylist": True,
        "socket_timeout": 20,
        "youtube_include_dash_manifest": False,
        "format": "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
        "extractor_args": {
            "youtube": {
                "player_client": ["android"],
                "player_skip": ["webpage"],
            }
        },
        "http_headers": {
            "User-Agent": "com.google.android.youtube/17.36.4 (Linux; U; Android 12; GB) gzip",
        },
    }

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(
            f"https://youtube.com/watch?v={video_id}",
            download=False,
        )

    formats = []
    for f in info.get("formats", []):
        if f.get("url") and f.get("height"):
            formats.append({
                "quality": f'{f["height"]}p',
                "url": f["url"],
                "ext": f.get("ext", "mp4"),
                "vcodec": f.get("vcodec"),
                "acodec": f.get("acodec"),
            })

    formats.sort(
        key=lambda item: int(item["quality"].replace("p", "")),
        reverse=True,
    )
    return {"id": video_id, "formats": formats}


@app.get("/extract")
def extract(
    id: str = Query(..., min_length=11, max_length=11),
    x_api_key: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
):
    expected = os.getenv("EXTRACTOR_API_KEY")
    if expected:
        supplied = x_api_key or (
            authorization.removeprefix("Bearer ").strip()
            if authorization else ""
        )
        if supplied != expected:
            raise HTTPException(status_code=401, detail="Unauthorized")
    if not VIDEO_ID_RE.fullmatch(id):
        raise HTTPException(
            status_code=400,
            detail="id must be an 11-character YouTube video ID",
        )

    future = executor.submit(_extract, id)
    try:
        result = future.result(timeout=25)
    except FutureTimeout:
        future.cancel()
        raise HTTPException(status_code=504, detail="Video extraction timed out")
    except yt_dlp.utils.DownloadError as exc:
        raise HTTPException(
            status_code=422,
            detail="Video is unavailable or cannot be extracted",
        ) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail="Extraction failed") from exc

    if not result["formats"]:
        raise HTTPException(status_code=404, detail="No formats found")
    return result
