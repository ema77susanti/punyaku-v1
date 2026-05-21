"""SQLAlchemy ORM models — channels, playlists, schedules, analytics, logs."""
from __future__ import annotations

import datetime as _dt
import enum
from typing import Optional

from sqlalchemy import (
    JSON, Boolean, DateTime, Enum, Float, ForeignKey, Integer, String, Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    """Common base for all ORM models."""


def _utcnow() -> _dt.datetime:
    return _dt.datetime.now(_dt.timezone.utc)


class StreamPlatform(str, enum.Enum):
    YOUTUBE = "youtube"
    TWITCH = "twitch"
    FACEBOOK = "facebook"
    TIKTOK = "tiktok"
    CUSTOM = "custom"


class ChannelStatus(str, enum.Enum):
    OFFLINE = "offline"
    STARTING = "starting"
    LIVE = "live"
    PAUSED = "paused"
    RECONNECTING = "reconnecting"
    STOPPING = "stopping"
    ERROR = "error"


class PlaylistMode(str, enum.Enum):
    SEQUENTIAL = "sequential"
    SHUFFLE = "shuffle"
    REPEAT_ONE = "repeat_one"
    REPEAT_ALL = "repeat_all"
    RANDOM_SMART = "random_smart"


class ScheduleAction(str, enum.Enum):
    START = "start"
    STOP = "stop"
    RESTART = "restart"


class Channel(Base):
    __tablename__ = "channels"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    platform: Mapped[StreamPlatform] = mapped_column(Enum(StreamPlatform), default=StreamPlatform.YOUTUBE)
    rtmp_url: Mapped[str] = mapped_column(String(512), default="rtmp://a.rtmp.youtube.com/live2")
    stream_key_encrypted: Mapped[str] = mapped_column(String(512), default="")
    thumbnail_path: Mapped[str] = mapped_column(String(512), default="")

    title: Mapped[str] = mapped_column(String(512), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    tags: Mapped[str] = mapped_column(Text, default="")
    category: Mapped[str] = mapped_column(String(128), default="")

    # Encoder overrides (None = inherit from settings)
    encoder_codec: Mapped[Optional[str]] = mapped_column(String(64), default=None)
    preset: Mapped[Optional[str]] = mapped_column(String(64), default=None)
    width: Mapped[Optional[int]] = mapped_column(Integer, default=None)
    height: Mapped[Optional[int]] = mapped_column(Integer, default=None)
    fps: Mapped[Optional[int]] = mapped_column(Integer, default=None)
    video_bitrate_kbps: Mapped[Optional[int]] = mapped_column(Integer, default=None)
    audio_bitrate_kbps: Mapped[Optional[int]] = mapped_column(Integer, default=None)
    loudnorm: Mapped[bool] = mapped_column(Boolean, default=True)

    auto_reconnect: Mapped[bool] = mapped_column(Boolean, default=True)
    auto_restart_on_failure: Mapped[bool] = mapped_column(Boolean, default=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)

    status: Mapped[ChannelStatus] = mapped_column(Enum(ChannelStatus), default=ChannelStatus.OFFLINE)
    last_started_at: Mapped[Optional[_dt.datetime]] = mapped_column(DateTime, default=None)
    last_stopped_at: Mapped[Optional[_dt.datetime]] = mapped_column(DateTime, default=None)

    created_at: Mapped[_dt.datetime] = mapped_column(DateTime, default=_utcnow)
    updated_at: Mapped[_dt.datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow)

    playlists: Mapped[list["Playlist"]] = relationship(
        back_populates="channel", cascade="all, delete-orphan",
    )
    schedules: Mapped[list["Schedule"]] = relationship(
        back_populates="channel", cascade="all, delete-orphan",
    )


class Playlist(Base):
    __tablename__ = "playlists"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    channel_id: Mapped[int] = mapped_column(ForeignKey("channels.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(128), default="default")
    mode: Mapped[PlaylistMode] = mapped_column(Enum(PlaylistMode), default=PlaylistMode.REPEAT_ALL)
    is_audio_overlay: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[_dt.datetime] = mapped_column(DateTime, default=_utcnow)

    channel: Mapped[Channel] = relationship(back_populates="playlists")
    items: Mapped[list["PlaylistItem"]] = relationship(
        back_populates="playlist", cascade="all, delete-orphan",
        order_by="PlaylistItem.order_index",
    )


class PlaylistItem(Base):
    __tablename__ = "playlist_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    playlist_id: Mapped[int] = mapped_column(ForeignKey("playlists.id", ondelete="CASCADE"))
    media_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    order_index: Mapped[int] = mapped_column(Integer, default=0)
    duration_seconds: Mapped[Optional[float]] = mapped_column(Float, default=None)
    weight: Mapped[float] = mapped_column(Float, default=1.0)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)

    playlist: Mapped[Playlist] = relationship(back_populates="items")


class Schedule(Base):
    __tablename__ = "schedules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    channel_id: Mapped[int] = mapped_column(ForeignKey("channels.id", ondelete="CASCADE"))
    action: Mapped[ScheduleAction] = mapped_column(Enum(ScheduleAction), default=ScheduleAction.START)
    # Cron-like fields. ``None`` means "any". Stored as comma-separated values.
    minute: Mapped[str] = mapped_column(String(64), default="0")
    hour: Mapped[str] = mapped_column(String(64), default="0")
    day_of_week: Mapped[str] = mapped_column(String(64), default="*")  # mon, tue, ...
    timezone: Mapped[str] = mapped_column(String(64), default="UTC")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    note: Mapped[str] = mapped_column(String(256), default="")

    channel: Mapped[Channel] = relationship(back_populates="schedules")


class StreamSession(Base):
    __tablename__ = "stream_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    channel_id: Mapped[int] = mapped_column(ForeignKey("channels.id", ondelete="CASCADE"))
    started_at: Mapped[_dt.datetime] = mapped_column(DateTime, default=_utcnow)
    ended_at: Mapped[Optional[_dt.datetime]] = mapped_column(DateTime, default=None)
    final_status: Mapped[Optional[str]] = mapped_column(String(64), default=None)
    average_bitrate_kbps: Mapped[Optional[float]] = mapped_column(Float, default=None)
    dropped_frames: Mapped[int] = mapped_column(Integer, default=0)
    total_frames: Mapped[int] = mapped_column(Integer, default=0)
    error_message: Mapped[str] = mapped_column(Text, default="")


class LogEntry(Base):
    __tablename__ = "log_entries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    timestamp: Mapped[_dt.datetime] = mapped_column(DateTime, default=_utcnow, index=True)
    level: Mapped[str] = mapped_column(String(16), default="INFO")
    source: Mapped[str] = mapped_column(String(64), default="app")
    channel_id: Mapped[Optional[int]] = mapped_column(Integer, default=None, index=True)
    message: Mapped[str] = mapped_column(Text, default="")


class APIKey(Base):
    __tablename__ = "api_keys"
    __table_args__ = (UniqueConstraint("provider", "label", name="uq_provider_label"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    provider: Mapped[str] = mapped_column(String(64))
    label: Mapped[str] = mapped_column(String(128))
    secret_encrypted: Mapped[str] = mapped_column(String(1024))
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[_dt.datetime] = mapped_column(DateTime, default=_utcnow)


class BackupRecord(Base):
    __tablename__ = "backups"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    created_at: Mapped[_dt.datetime] = mapped_column(DateTime, default=_utcnow)
    file_path: Mapped[str] = mapped_column(String(512))
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    note: Mapped[str] = mapped_column(String(256), default="")


class AnalyticsSample(Base):
    """Per-second snapshot of system + stream metrics used by analytics graphs."""
    __tablename__ = "analytics_samples"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    timestamp: Mapped[_dt.datetime] = mapped_column(DateTime, default=_utcnow, index=True)
    cpu_percent: Mapped[float] = mapped_column(Float, default=0.0)
    ram_percent: Mapped[float] = mapped_column(Float, default=0.0)
    gpu_percent: Mapped[float] = mapped_column(Float, default=0.0)
    network_up_kbps: Mapped[float] = mapped_column(Float, default=0.0)
    network_down_kbps: Mapped[float] = mapped_column(Float, default=0.0)
    active_channels: Mapped[int] = mapped_column(Integer, default=0)


class KeyValueStore(Base):
    """Simple typed key/value bag for app-wide flags + counters."""
    __tablename__ = "kv_store"

    key: Mapped[str] = mapped_column(String(128), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[_dt.datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow)
