import os
import re
from functools import lru_cache
from typing import Any

from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from yt_dlp import YoutubeDL
from yt_dlp.utils import DownloadError

app = FastAPI(title="SnapDragon Video Extractor", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET"],
    allow_headers=["*"],
)

VIDEO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{6,20}$")
API_KEY = os.getenv("EXTRACTOR_API_KEY", "")

@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}

def extract_video(video_id: str) -> dict[str, Any]:
    # IDs are inserted only into this fixed YouTube URL; arbitrary URLs are rejected.
    target = f"https://www.youtube.com/watch?v={video_id}"
    options = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "noplaylist": True,
        "extractor_retries": 2,
        "socket_timeout": 15,
        "format": "best[ext=mp4][vcodec!=none][acodec!=none]/best[ext=mp4]",
    }
    with YoutubeDL(options) as ydl:
        info = ydl.extract_info(target, download=False)

    formats = []
    seen = set()
    for item in info.get("formats", []):
        url = item.get("url")
        if not url or item.get("ext") != "mp4":
            continue
        if item.get("vcodec") in (None, "none") or item.get("acodec") in (None, "none"):
            continue
        height = item.get("height")
        if not height:
            continue
        key = (height, url)
        if key in seen:
            continue
        seen.add(key)
        formats.append({
            "quality": f"{height}p",
            "url": url,
            "ext": "mp4",
        })

    formats.sort(key=lambda f: int(f["quality"][:-1]), reverse=True)
    # Keep the highest URL for each advertised quality.
    unique = {}
    for item in formats:
        unique.setdefault(item["quality"], item)
    return {"id": video_id, "formats": list(unique.values())}

@app.get("/extract")
def extract(
    id: str = Query(..., min_length=6, max_length=20),
    x_api_key: str | None = Header(default=None),
):
    if not VIDEO_ID_RE.fullmatch(id):
        raise HTTPException(status_code=400, detail="Invalid video ID")
    if API_KEY and x_api_key != API_KEY:
        raise HTTPException(status_code=401, detail="Unauthorized")
    try:
        result = extract_video(id)
        if not result["formats"]:
            raise HTTPException(status_code=404, detail="No progressive MP4 formats found")
        return result
    except HTTPException:
        raise
    except DownloadError as exc:
        raise HTTPException(status_code=502, detail="Video extraction failed") from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail="Video extraction failed") from exc
