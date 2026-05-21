"""FFmpeg discovery + encoder capability detection."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from app.config.paths import APP_DIRS


@dataclass
class FFmpegStatus:
    installed: bool
    path: Optional[str]
    version: Optional[str]
    build: Optional[str]
    encoders: list[str]


HARDWARE_ENCODERS = {
    "nvidia": ["h264_nvenc", "hevc_nvenc", "av1_nvenc"],
    "amd": ["h264_amf", "hevc_amf", "av1_amf"],
    "intel": ["h264_qsv", "hevc_qsv", "av1_qsv"],
    "apple": ["h264_videotoolbox", "hevc_videotoolbox"],
}


def bundled_ffmpeg_path() -> Optional[Path]:
    """Return the path to ffmpeg bundled inside the app's ``ffmpeg/`` dir if present."""
    base = APP_DIRS.ffmpeg
    for cand in (
        base / "bin" / "ffmpeg.exe",
        base / "bin" / "ffmpeg",
        base / "ffmpeg.exe",
        base / "ffmpeg",
    ):
        if cand.exists() and cand.is_file():
            return cand
    return None


def discover_ffmpeg() -> Optional[str]:
    """Return the best-known ffmpeg path, preferring bundled installs."""
    bundled = bundled_ffmpeg_path()
    if bundled:
        return str(bundled)
    return shutil.which("ffmpeg")


def discover_ffprobe() -> Optional[str]:
    ff = discover_ffmpeg()
    if ff:
        candidate = Path(ff).with_name("ffprobe" + (".exe" if os.name == "nt" else ""))
        if candidate.exists():
            return str(candidate)
    return shutil.which("ffprobe")


def _run(cmd: list[str], timeout: int = 6) -> tuple[int, str]:
    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout,
            creationflags=_no_window_flag(),
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return 1, ""
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def _no_window_flag() -> int:
    """Hide subprocess console windows on Windows; no-op elsewhere."""
    if os.name == "nt":
        return 0x08000000  # CREATE_NO_WINDOW
    return 0


def list_encoders(ffmpeg_path: str) -> list[str]:
    code, out = _run([ffmpeg_path, "-hide_banner", "-encoders"])
    if code != 0:
        return []
    encoders: list[str] = []
    for line in out.splitlines():
        m = re.match(r"\s*[VAS]\.+\s+(\S+)\s+", line)
        if m:
            encoders.append(m.group(1))
    return encoders


def detect_status() -> FFmpegStatus:
    path = discover_ffmpeg()
    if not path:
        return FFmpegStatus(installed=False, path=None, version=None, build=None, encoders=[])
    code, out = _run([path, "-version"])
    version = None
    build = None
    if code == 0:
        m = re.search(r"ffmpeg version (\S+)", out)
        if m:
            version = m.group(1)
        m2 = re.search(r"built with (.+)", out)
        if m2:
            build = m2.group(1).strip()
    encoders = list_encoders(path)
    return FFmpegStatus(installed=True, path=path, version=version, build=build, encoders=encoders)


def best_encoder(encoders: list[str], gpu_vendors: list[str]) -> str:
    """Pick the best available H.264 encoder based on detected GPU vendors."""
    vendors = {v.lower() for v in gpu_vendors}
    if "nvidia" in vendors and "h264_nvenc" in encoders:
        return "h264_nvenc"
    if "amd" in vendors and "h264_amf" in encoders:
        return "h264_amf"
    if "intel" in vendors and "h264_qsv" in encoders:
        return "h264_qsv"
    if "h264_videotoolbox" in encoders:
        return "h264_videotoolbox"
    return "libx264"
