"""Repository helpers — small wrappers around session_scope for common queries."""
from __future__ import annotations

import datetime as _dt
from typing import Iterable, Optional

from sqlalchemy import desc, select

from app.database.db import session_scope
from app.database.models import (
    AnalyticsSample, BackupRecord, Channel, ChannelStatus, KeyValueStore,
    LogEntry, Playlist, PlaylistItem, PlaylistMode, Schedule, StreamSession,
)


def list_channels(include_disabled: bool = True) -> list[Channel]:
    with session_scope() as s:
        stmt = select(Channel).order_by(Channel.name.asc())
        rows = list(s.scalars(stmt).all())
        if not include_disabled:
            rows = [r for r in rows if r.enabled]
        # Detach so the caller can use them after the session closes.
        for r in rows:
            s.expunge(r)
        return rows


def get_channel(channel_id: int) -> Optional[Channel]:
    with session_scope() as s:
        ch = s.get(Channel, channel_id)
        if ch is not None:
            s.expunge(ch)
        return ch


def create_channel(**fields) -> Channel:
    with session_scope() as s:
        ch = Channel(**fields)
        s.add(ch)
        s.flush()
        s.refresh(ch)
        s.expunge(ch)
        return ch


def update_channel(channel_id: int, **fields) -> Optional[Channel]:
    with session_scope() as s:
        ch = s.get(Channel, channel_id)
        if ch is None:
            return None
        for k, v in fields.items():
            if hasattr(ch, k):
                setattr(ch, k, v)
        ch.updated_at = _dt.datetime.now(_dt.timezone.utc)
        s.flush()
        s.refresh(ch)
        s.expunge(ch)
        return ch


def delete_channel(channel_id: int) -> bool:
    with session_scope() as s:
        ch = s.get(Channel, channel_id)
        if ch is None:
            return False
        s.delete(ch)
        return True


def set_channel_status(channel_id: int, status: ChannelStatus, *, started: bool = False, stopped: bool = False) -> None:
    with session_scope() as s:
        ch = s.get(Channel, channel_id)
        if ch is None:
            return
        ch.status = status
        now = _dt.datetime.now(_dt.timezone.utc)
        if started:
            ch.last_started_at = now
        if stopped:
            ch.last_stopped_at = now


def get_or_create_default_playlist(channel_id: int, audio: bool = False) -> Playlist:
    with session_scope() as s:
        stmt = select(Playlist).where(Playlist.channel_id == channel_id, Playlist.is_audio_overlay == audio)
        existing = s.scalars(stmt).first()
        if existing:
            s.expunge(existing)
            return existing
        pl = Playlist(channel_id=channel_id, name="audio" if audio else "video", is_audio_overlay=audio)
        s.add(pl)
        s.flush()
        s.refresh(pl)
        s.expunge(pl)
        return pl


def list_playlist_items(playlist_id: int) -> list[PlaylistItem]:
    with session_scope() as s:
        stmt = select(PlaylistItem).where(PlaylistItem.playlist_id == playlist_id).order_by(PlaylistItem.order_index)
        rows = list(s.scalars(stmt).all())
        for r in rows:
            s.expunge(r)
        return rows


def add_playlist_item(playlist_id: int, media_path: str, duration_seconds: Optional[float] = None,
                      weight: float = 1.0) -> PlaylistItem:
    with session_scope() as s:
        stmt = select(PlaylistItem).where(PlaylistItem.playlist_id == playlist_id)
        existing = list(s.scalars(stmt).all())
        next_idx = (max((i.order_index for i in existing), default=-1) + 1) if existing else 0
        item = PlaylistItem(
            playlist_id=playlist_id, media_path=media_path, order_index=next_idx,
            duration_seconds=duration_seconds, weight=weight,
        )
        s.add(item)
        s.flush()
        s.refresh(item)
        s.expunge(item)
        return item


def remove_playlist_item(item_id: int) -> bool:
    with session_scope() as s:
        item = s.get(PlaylistItem, item_id)
        if item is None:
            return False
        s.delete(item)
        return True


def set_playlist_mode(playlist_id: int, mode: PlaylistMode) -> None:
    with session_scope() as s:
        pl = s.get(Playlist, playlist_id)
        if pl is None:
            return
        pl.mode = mode


def reorder_playlist(playlist_id: int, ordered_ids: Iterable[int]) -> None:
    with session_scope() as s:
        for idx, item_id in enumerate(ordered_ids):
            item = s.get(PlaylistItem, item_id)
            if item is not None and item.playlist_id == playlist_id:
                item.order_index = idx


def list_schedules(channel_id: Optional[int] = None) -> list[Schedule]:
    with session_scope() as s:
        stmt = select(Schedule)
        if channel_id is not None:
            stmt = stmt.where(Schedule.channel_id == channel_id)
        rows = list(s.scalars(stmt).all())
        for r in rows:
            s.expunge(r)
        return rows


def add_schedule(**fields) -> Schedule:
    with session_scope() as s:
        sc = Schedule(**fields)
        s.add(sc)
        s.flush()
        s.refresh(sc)
        s.expunge(sc)
        return sc


def delete_schedule(schedule_id: int) -> bool:
    with session_scope() as s:
        sc = s.get(Schedule, schedule_id)
        if sc is None:
            return False
        s.delete(sc)
        return True


def record_log(level: str, source: str, message: str, channel_id: Optional[int] = None) -> None:
    with session_scope() as s:
        s.add(LogEntry(level=level, source=source, message=message, channel_id=channel_id))


def fetch_logs(limit: int = 500, level: Optional[str] = None, source: Optional[str] = None,
               channel_id: Optional[int] = None) -> list[LogEntry]:
    with session_scope() as s:
        stmt = select(LogEntry).order_by(desc(LogEntry.id)).limit(limit)
        if level:
            stmt = stmt.where(LogEntry.level == level)
        if source:
            stmt = stmt.where(LogEntry.source == source)
        if channel_id is not None:
            stmt = stmt.where(LogEntry.channel_id == channel_id)
        rows = list(s.scalars(stmt).all())
        for r in rows:
            s.expunge(r)
        return rows


def start_session(channel_id: int) -> StreamSession:
    with session_scope() as s:
        sess = StreamSession(channel_id=channel_id)
        s.add(sess)
        s.flush()
        s.refresh(sess)
        s.expunge(sess)
        return sess


def end_session(session_id: int, *, final_status: str, avg_bitrate: Optional[float] = None,
                dropped: int = 0, total: int = 0, error: str = "") -> None:
    with session_scope() as s:
        sess = s.get(StreamSession, session_id)
        if sess is None:
            return
        sess.ended_at = _dt.datetime.now(_dt.timezone.utc)
        sess.final_status = final_status
        sess.average_bitrate_kbps = avg_bitrate
        sess.dropped_frames = dropped
        sess.total_frames = total
        sess.error_message = error


def push_analytics(cpu: float, ram: float, gpu: float, up: float, down: float, active: int) -> None:
    with session_scope() as s:
        s.add(AnalyticsSample(
            cpu_percent=cpu, ram_percent=ram, gpu_percent=gpu,
            network_up_kbps=up, network_down_kbps=down, active_channels=active,
        ))


def recent_analytics(limit: int = 300) -> list[AnalyticsSample]:
    with session_scope() as s:
        stmt = select(AnalyticsSample).order_by(desc(AnalyticsSample.id)).limit(limit)
        rows = list(s.scalars(stmt).all())
        for r in rows:
            s.expunge(r)
        return rows


def aggregate_streaming_hours() -> float:
    with session_scope() as s:
        rows = list(s.scalars(select(StreamSession)).all())
        total = 0.0
        for r in rows:
            if r.ended_at and r.started_at:
                total += (r.ended_at - r.started_at).total_seconds()
        return total / 3600.0


def add_backup_record(file_path: str, size_bytes: int, note: str = "") -> BackupRecord:
    with session_scope() as s:
        rec = BackupRecord(file_path=file_path, size_bytes=size_bytes, note=note)
        s.add(rec)
        s.flush()
        s.refresh(rec)
        s.expunge(rec)
        return rec


def list_backups() -> list[BackupRecord]:
    with session_scope() as s:
        stmt = select(BackupRecord).order_by(desc(BackupRecord.created_at))
        rows = list(s.scalars(stmt).all())
        for r in rows:
            s.expunge(r)
        return rows


def kv_get(key: str, default: str = "") -> str:
    with session_scope() as s:
        row = s.get(KeyValueStore, key)
        return row.value if row else default


def kv_set(key: str, value: str) -> None:
    with session_scope() as s:
        row = s.get(KeyValueStore, key)
        if row is None:
            s.add(KeyValueStore(key=key, value=value))
        else:
            row.value = value
