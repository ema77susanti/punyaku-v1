"""Centralised filesystem paths used by the application.

Resolves at import time and creates the directories on demand. Works for both
direct ``python main.py`` execution and Nuitka onefile builds.
"""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path


def _runtime_root() -> Path:
    """Return the user-writable root for runtime data.

    - In dev: repo root (one above ``app``).
    - In a frozen build: alongside the executable.
    """
    if getattr(sys, "frozen", False) or "__compiled__" in globals():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


_ROOT = _runtime_root()


@dataclass(frozen=True)
class _AppDirs:
    root: Path = _ROOT
    logs: Path = _ROOT / "logs"
    database: Path = _ROOT / "database"
    config: Path = _ROOT / "config"
    themes: Path = _ROOT / "themes"
    assets: Path = _ROOT / "assets"
    temp: Path = _ROOT / "temp"
    cache: Path = _ROOT / "cache"
    backup: Path = _ROOT / "backup"
    ffmpeg: Path = _ROOT / "ffmpeg"
    media: Path = _ROOT / "media"
    thumbnails: Path = _ROOT / "thumbnails"
    secrets: Path = _ROOT / ".secrets"

    def all(self) -> list[Path]:
        return [
            self.logs, self.database, self.config, self.themes, self.assets,
            self.temp, self.cache, self.backup, self.ffmpeg, self.media,
            self.thumbnails, self.secrets,
        ]


APP_DIRS = _AppDirs()


def ensure_directories() -> None:
    """Create all runtime directories with safe permissions."""
    for d in APP_DIRS.all():
        d.mkdir(parents=True, exist_ok=True)
    # Tighten secret dir on POSIX systems.
    if os.name == "posix":
        try:
            os.chmod(APP_DIRS.secrets, 0o700)
        except OSError:
            pass


def db_url() -> str:
    """Return the SQLAlchemy URL for the primary SQLite database."""
    return f"sqlite:///{(APP_DIRS.database / 'asmr_broadcaster.db').as_posix()}"


def config_file() -> Path:
    return APP_DIRS.config / "config.json"


def license_file() -> Path:
    return APP_DIRS.secrets / "license.dat"


def key_file() -> Path:
    return APP_DIRS.secrets / "master.key"
