"""FFmpeg lifecycle service.

- Detects current installation (or bundled copy).
- Downloads the official Windows/macOS/Linux static builds when missing.
- Exposes a Qt-signal-friendly :class:`FFmpegInstaller` for the GUI.
"""
from __future__ import annotations

import io
import os
import platform
import shutil
import stat
import sys
import tarfile
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

import httpx

from app.config.paths import APP_DIRS
from app.core.ffmpeg_detector import FFmpegStatus, detect_status
from app.core.logger import get_logger

log = get_logger("ffmpeg.manager")

# Maintained download URLs (official mirrors / well-known static-build hosts).
_DOWNLOAD_URLS = {
    "windows-x86_64": "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip",
    "linux-x86_64":   "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-linux64-gpl.tar.xz",
    "linux-arm64":    "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-linuxarm64-gpl.tar.xz",
    "darwin-x86_64":  "https://evermeet.cx/ffmpeg/ffmpeg-7.1.zip",
    "darwin-arm64":   "https://evermeet.cx/ffmpeg/ffmpeg-7.1.zip",
}


def current_platform_key() -> Optional[str]:
    system = platform.system().lower()
    machine = platform.machine().lower()
    if system == "windows":
        return "windows-x86_64"
    if system == "linux":
        if machine in ("aarch64", "arm64"):
            return "linux-arm64"
        return "linux-x86_64"
    if system == "darwin":
        if machine == "arm64":
            return "darwin-arm64"
        return "darwin-x86_64"
    return None


@dataclass
class InstallProgress:
    stage: str           # "downloading" | "extracting" | "verifying" | "done" | "error"
    percent: float       # 0..100
    message: str = ""
    bytes_downloaded: int = 0
    bytes_total: int = 0


ProgressCallback = Callable[[InstallProgress], None]


class FFmpegInstaller:
    """Synchronous installer designed to run on a worker thread.

    The GUI listens to ``progress_cb`` for incremental updates.
    """

    def __init__(self, progress_cb: Optional[ProgressCallback] = None) -> None:
        self._cb = progress_cb or (lambda _p: None)

    def _emit(self, stage: str, percent: float, message: str = "",
              bytes_dl: int = 0, bytes_total: int = 0) -> None:
        self._cb(InstallProgress(
            stage=stage, percent=max(0.0, min(100.0, percent)),
            message=message, bytes_downloaded=bytes_dl, bytes_total=bytes_total,
        ))

    def status(self) -> FFmpegStatus:
        return detect_status()

    def install(self) -> FFmpegStatus:
        key = current_platform_key()
        if not key:
            self._emit("error", 0.0, f"Unsupported platform: {platform.system()}/{platform.machine()}")
            return self.status()

        url = _DOWNLOAD_URLS[key]
        target_dir = APP_DIRS.ffmpeg
        target_dir.mkdir(parents=True, exist_ok=True)

        archive_path = target_dir / Path(url).name
        try:
            self._download(url, archive_path)
            self._extract(archive_path, target_dir)
            self._normalise_layout(target_dir)
            archive_path.unlink(missing_ok=True)
        except Exception as exc:  # noqa: BLE001
            log.error("FFmpeg install failed: %s", exc)
            self._emit("error", 0.0, str(exc))
            return self.status()

        self._emit("verifying", 95.0, "Verifying installation…")
        status = self.status()
        if status.installed:
            self._emit("done", 100.0, f"FFmpeg {status.version or ''} installed.")
        else:
            self._emit("error", 100.0, "Installation completed but ffmpeg binary not found.")
        return status

    def _download(self, url: str, dest: Path) -> None:
        self._emit("downloading", 0.0, f"Downloading {url}")
        with httpx.Client(follow_redirects=True, timeout=httpx.Timeout(60.0, connect=30.0)) as client:
            with client.stream("GET", url) as resp:
                resp.raise_for_status()
                total = int(resp.headers.get("Content-Length", "0"))
                downloaded = 0
                with open(dest, "wb") as f:
                    for chunk in resp.iter_bytes(chunk_size=64 * 1024):
                        if not chunk:
                            continue
                        f.write(chunk)
                        downloaded += len(chunk)
                        pct = (downloaded / total * 80.0) if total else 50.0
                        self._emit("downloading", pct,
                                   f"Downloaded {downloaded / 1024 / 1024:.1f} MB",
                                   downloaded, total)

    def _extract(self, archive: Path, dest: Path) -> None:
        self._emit("extracting", 82.0, f"Extracting {archive.name}")
        if archive.suffix == ".zip" or archive.name.endswith(".zip"):
            with zipfile.ZipFile(archive) as zf:
                zf.extractall(dest)
        elif archive.name.endswith(".tar.xz") or archive.suffix == ".xz":
            with tarfile.open(archive, "r:xz") as tf:
                tf.extractall(dest)
        elif archive.name.endswith(".tar.gz") or archive.suffix == ".tgz":
            with tarfile.open(archive, "r:gz") as tf:
                tf.extractall(dest)
        else:
            # Some macOS builds ship as a bare binary in a zip; treat unknown as zip.
            try:
                with zipfile.ZipFile(archive) as zf:
                    zf.extractall(dest)
            except zipfile.BadZipFile as exc:  # noqa: BLE001
                raise RuntimeError(f"Unknown archive format: {archive.name}") from exc

    def _normalise_layout(self, dest: Path) -> None:
        """Ensure ``dest/bin/ffmpeg(.exe)`` exists, regardless of archive structure."""
        bin_dir = dest / "bin"
        bin_dir.mkdir(exist_ok=True)
        exe_names = ("ffmpeg", "ffmpeg.exe", "ffprobe", "ffprobe.exe", "ffplay", "ffplay.exe")
        for root, _dirs, files in os.walk(dest):
            for fname in files:
                if fname.lower() in exe_names:
                    src = Path(root) / fname
                    tgt = bin_dir / fname.lower()
                    if src != tgt:
                        shutil.copy2(src, tgt)
                    # Make executable on POSIX systems.
                    if os.name == "posix":
                        try:
                            tgt.chmod(tgt.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
                        except OSError:
                            pass

    def set_path_env(self) -> None:
        """Add the bundled bin directory to ``PATH`` for this process."""
        bin_dir = APP_DIRS.ffmpeg / "bin"
        if bin_dir.exists():
            sep = ";" if os.name == "nt" else ":"
            current = os.environ.get("PATH", "")
            if str(bin_dir) not in current.split(sep):
                os.environ["PATH"] = f"{bin_dir}{sep}{current}"

    def repair(self) -> FFmpegStatus:
        """Re-install on top of the existing folder (preserves user content)."""
        log.info("Repairing FFmpeg install…")
        return self.install()


def ensure_ffmpeg_path_env() -> None:
    """Convenience helper called on startup."""
    FFmpegInstaller().set_path_env()
