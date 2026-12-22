import pytest
from fastapi import HTTPException

from main import (
    DownloadUrlRequest,
    choose_format,
    create_download_token,
    read_download_token,
    validate_source_url,
)


def test_accepts_public_https_url():
    assert validate_source_url("https://www.youtube.com/watch?v=abc") == "https://www.youtube.com/watch?v=abc"


@pytest.mark.parametrize("url", [
    "file:///etc/passwd",
    "http://127.0.0.1/admin",
    "http://169.254.169.254/latest/meta-data",
    "http://localhost/private",
    "https://service.internal/path",
])
def test_rejects_local_or_non_http_urls(url):
    with pytest.raises(HTTPException):
        validate_source_url(url)


def test_selects_progressive_video_by_default():
    formats = [
        {"format_id": "audio", "audio_only": True, "video_only": False, "progressive": False, "height": None, "abr": 128, "tbr": 128, "filesize": 1},
        {"format_id": "360", "audio_only": False, "video_only": False, "progressive": True, "height": 360, "tbr": 500, "filesize": 2},
        {"format_id": "720", "audio_only": False, "video_only": False, "progressive": True, "height": 720, "tbr": 1500, "filesize": 3},
    ]
    selected = choose_format(formats, DownloadUrlRequest(url="https://example.com/video"))
    assert selected["format_id"] == "720"


def test_selects_audio_only_when_requested():
    formats = [
        {"format_id": "video", "audio_only": False, "video_only": False, "progressive": True, "height": 720, "tbr": 1200, "abr": 0, "filesize": 2},
        {"format_id": "audio", "audio_only": True, "video_only": False, "progressive": False, "height": None, "tbr": 0, "abr": 192, "filesize": 1},
    ]
    selected = choose_format(formats, DownloadUrlRequest(url="https://example.com/video", audio_only=True))
    assert selected["format_id"] == "audio"


def test_selects_best_video_only_when_merge_is_needed():
    formats = [
        {"format_id": "v1080", "audio_only": False, "video_only": True, "progressive": False, "height": 1080, "tbr": 2000, "abr": 0, "filesize": 2},
        {"format_id": "audio", "audio_only": True, "video_only": False, "progressive": False, "height": None, "tbr": 0, "abr": 192, "filesize": 1},
    ]
    selected = choose_format(formats, DownloadUrlRequest(url="https://example.com/video"))
    assert selected["format_id"] == "v1080"


def test_download_token_is_signed_and_expires():
    token = create_download_token("https://example.com/video", "137", False, True, "mp3", "test-secret", now=100)
    payload = read_download_token(token, "test-secret", now=101)
    assert payload["format_id"] == "137"
    with pytest.raises(HTTPException):
        read_download_token(token, "wrong-secret", now=101)
    with pytest.raises(HTTPException):
        read_download_token(token, "test-secret", now=1000)
