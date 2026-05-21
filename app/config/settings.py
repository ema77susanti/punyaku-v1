"""Application settings backed by Pydantic + JSON file persistence."""
from __future__ import annotations

import json
import threading
from functools import lru_cache
from typing import Literal

from pydantic import BaseModel, Field

from app.config.paths import config_file


class EncoderProfile(BaseModel):
    """Default encoder profile applied when channels do not override."""
    codec: Literal["libx264", "h264_nvenc", "h264_amf", "h264_qsv", "libx265", "hevc_nvenc"] = "libx264"
    preset: str = "veryfast"
    pix_fmt: str = "yuv420p"
    keyint_seconds: int = 2
    audio_codec: Literal["aac", "libfdk_aac", "libopus"] = "aac"
    audio_bitrate_kbps: int = 160
    audio_sample_rate: int = 44100


class StreamingDefaults(BaseModel):
    width: int = 1920
    height: int = 1080
    fps: int = 30
    video_bitrate_kbps: int = 4500
    maxrate_kbps: int = 5000
    bufsize_kbps: int = 9000
    reconnect_delay_seconds: int = 5
    max_reconnect_attempts: int = 0  # 0 = infinite (24/7 mode)
    crossfade_seconds: float = 0.0
    loudnorm: bool = True


class AppSettings(BaseModel):
    theme: Literal["cyberpunk", "midnight", "purple_neon", "dark_premium"] = "cyberpunk"
    language: Literal["en", "id"] = "id"
    auto_launch_on_boot: bool = False
    minimize_to_tray_on_close: bool = True
    notifications_enabled: bool = True
    notification_sound: bool = False
    auto_backup_enabled: bool = True
    auto_backup_interval_hours: int = 24
    cache_size_mb: int = 1024
    remote_enabled: bool = True
    remote_host: str = "0.0.0.0"
    remote_port: int = 8765
    remote_token: str = ""  # Set on first run; required for remote API.
    watchdog_enabled: bool = True
    watchdog_interval_seconds: int = 5
    network_monitor_enabled: bool = True
    youtube_client_secret_path: str = ""
    openai_api_key: str = ""
    ai_model: str = "gpt-4o-mini"
    encoder: EncoderProfile = Field(default_factory=EncoderProfile)
    streaming: StreamingDefaults = Field(default_factory=StreamingDefaults)


class Settings:
    """Settings repository with atomic JSON persistence."""

    _lock = threading.Lock()

    def __init__(self) -> None:
        self._data = AppSettings()
        self._loaded = False

    def load(self) -> AppSettings:
        path = config_file()
        if path.exists():
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
                self._data = AppSettings(**raw)
            except (json.JSONDecodeError, ValueError):
                # Corrupt file: keep defaults but back up the original.
                bad = path.with_suffix(".bad.json")
                path.rename(bad)
        if not self._data.remote_token:
            import secrets as _s
            self._data.remote_token = _s.token_urlsafe(24)
            self.save()
        self._loaded = True
        return self._data

    def save(self) -> None:
        with self._lock:
            path = config_file()
            tmp = path.with_suffix(".tmp")
            tmp.write_text(self._data.model_dump_json(indent=2), encoding="utf-8")
            tmp.replace(path)

    @property
    def data(self) -> AppSettings:
        if not self._loaded:
            self.load()
        return self._data

    def update(self, **kwargs) -> AppSettings:
        merged = self.data.model_dump()
        merged.update(kwargs)
        self._data = AppSettings(**merged)
        self.save()
        return self._data

    def replace(self, new: AppSettings) -> None:
        self._data = new
        self.save()


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    s = Settings()
    s.load()
    return s
