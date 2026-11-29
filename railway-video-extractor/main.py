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
    url = f"https://www.youtube.com/watch?v={video_id}"
    opts = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "noplaylist": True,
        "socket_timeout": 12,
        "extractor_retries": 1,
        "fragment_retries": 1,
        "ignoreerrors": False,
    }
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=False)

    formats = info.get("formats") or []
    wanted = (1080, 720, 360)
    output = []
    seen = set()
    for height in wanted:
        candidates = [
            f for f in formats
            if f.get("url")
            and f.get("height") == height
            and f.get("ext") == "mp4"
            and f.get("vcodec") not in (None, "none")
            and f.get("acodec") not in (None, "none")
        ]
        if not candidates:
            # Fall back to a combined audio/video MP4 format at or below this target.
            candidates = [
                f for f in formats
                if f.get("url")
                and f.get("height")
                and f.get("height") <= height
                and f.get("ext") == "mp4"
                and f.get("vcodec") not in (None, "none")
                and f.get("acodec") not in (None, "none")
            ]
        if candidates:
            chosen = max(candidates, key=lambda f: (f.get("height") or 0, f.get("tbr") or 0))
            direct_url = chosen["url"]
            if direct_url not in seen:
                output.append({"quality": f"{chosen.get('height') or height}p", "url": direct_url, "ext": "mp4"})
                seen.add(direct_url)
    return {"id": video_id, "formats": output}

@app.get("/extract")
def extract(
    id: str = Query(..., min_length=11, max_length=11),
    x_api_key: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
):
    expected = os.getenv("EXTRACTOR_API_KEY")
    if expected:
        supplied = x_api_key or (authorization.removeprefix("Bearer ").strip() if authorization else "")
        if supplied != expected:
            raise HTTPException(status_code=401, detail="Unauthorized")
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
        raise HTTPException(status_code=404, detail="No compatible MP4 formats found")
    return result
