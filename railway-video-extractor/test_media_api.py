import re

from fastapi import HTTPException

import main


def test_common_and_nonstandard_source_resolutions_are_accepted():
    for height in (144, 240, 360, 432, 480, 720, 1080, 1440, 2160, 4320):
        quality = f"{height}p"
        assert main.QUALITY_RE.fullmatch(quality)
        assert main.CreateTask(video_id="abcdefghijk", quality=quality).quality == quality


def test_invalid_quality_is_rejected():
    for quality in ("0p", "1080", "8k", "99999p", "hd"):
        assert main.QUALITY_RE.fullmatch(quality) is None


def test_video_id_validation():
    main._validate_video_id("abcdefghijk")
    try:
        main._validate_video_id("short")
    except HTTPException as exc:
        assert exc.status_code == 400
    else:
        raise AssertionError("Invalid video ID was accepted")


def test_media_task_routes_are_registered():
    paths = {route.path for route in main.app.routes}
    assert "/api/v1/tasks" in paths
    assert "/api/v1/tasks/{task_id}" in paths
    assert "/api/v1/tasks/{task_id}/cancel" in paths
    assert "/api/v1/tasks/{task_id}/file" in paths
