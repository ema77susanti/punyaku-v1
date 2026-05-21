"""Playlist helpers — probing media duration, validating paths."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Optional

from app.core.ffmpeg_detector import discover_ffprobe
from app.core.logger import get_logger

log = get_logger("playlist.service")

VIDEO_EXTS = {".mp4", ".mkv", ".mov", ".avi", ".webm", ".flv", ".ts", ".m4v"}
AUDIO_EXTS = {".mp3", ".m4a", ".wav", ".flac", ".aac", ".ogg", ".opus"}


def is_media(path: Path) -> bool:
    return path.suffix.lower() in (VIDEO_EXTS | AUDIO_EXTS)


def probe_duration(media_path: str) -> Optional[float]:
    """Return duration in seconds via ``ffprobe``, or ``None`` if unavailable."""
    ffprobe = discover_ffprobe()
    if not ffprobe:
        return None
    try:
        out = subprocess.check_output(
            [ffprobe, "-v", "error", "-print_format", "json",
             "-show_format", "-show_streams", media_path],
            text=True, stderr=subprocess.DEVNULL, timeout=10,
        )
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, FileNotFoundError):
        return None
    try:
        data = json.loads(out)
        fmt = data.get("format", {})
        dur = fmt.get("duration")
        if dur is not None:
            return float(dur)
        for stream in data.get("streams", []):
            if stream.get("duration") is not None:
                return float(stream["duration"])
    except (ValueError, KeyError) as exc:
        log.debug("Could not parse ffprobe output for %s: %s", media_path, exc)
    return None
