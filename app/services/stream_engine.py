"""Streaming engine — orchestrates one FFmpeg subprocess per channel.

Design goals
------------
* Real broadcasting: each ``ChannelStream`` spawns ``ffmpeg`` against the
  configured playlist and pushes to the channel's RTMP endpoint.
* 24/7 stability: automatic reconnect with exponential backoff, watchdog
  health checks, and dropped-frame monitoring parsed from FFmpeg's stderr.
* Hardware encoding: NVENC / AMF / QSV chosen automatically from detected
  encoders, with software fallback (libx264).
* Concurrency: one supervisor thread per channel keeps the whole engine
  asyncio-friendly; the GUI talks to the engine via thread-safe accessors.
"""
from __future__ import annotations

import datetime as _dt
import os
import random
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

from app.config.paths import APP_DIRS
from app.config.settings import get_settings
from app.core.crypto import decrypt
from app.core.ffmpeg_detector import discover_ffmpeg
from app.core.logger import get_logger
from app.database.models import Channel, ChannelStatus, PlaylistMode
from app.database.repositories import (
    end_session, list_playlist_items, set_channel_status, start_session,
)

log = get_logger("stream.engine")

ProgressCallback = Callable[["StreamMetrics"], None]
StatusCallback = Callable[[int, ChannelStatus, str], None]


@dataclass
class StreamMetrics:
    channel_id: int
    fps: float = 0.0
    bitrate_kbps: float = 0.0
    frame: int = 0
    dropped_frames: int = 0
    speed: float = 0.0
    time_seconds: float = 0.0
    started_at: Optional[_dt.datetime] = None
    last_update: Optional[_dt.datetime] = None
    encoder: str = ""
    target: str = ""


# Regex that parses FFmpeg's progress lines (``-progress -``) and stderr.
_PROGRESS_RE = re.compile(r"^(?P<key>[a-zA-Z_]+)=(?P<val>.+)$")
_DROP_RE = re.compile(r"drop=\s*(\d+)")
_FPS_RE = re.compile(r"fps=\s*([\d.]+)")
_BITRATE_RE = re.compile(r"bitrate=\s*([\d.]+)\s*kbits/s")
_SPEED_RE = re.compile(r"speed=\s*([\d.]+)x")


def _is_remote_url(p: str) -> bool:
    return p.startswith(("http://", "https://", "rtmp://", "rtmps://", "srt://"))


def _quote_ffconcat(path: str) -> str:
    return path.replace("'", "'\\''")


def _build_concat_file(items: list[str], shuffle: bool, repeat: bool, dest: Path) -> Path:
    """Write a ``concat`` demuxer file. With ``repeat=True`` we repeat the
    list a large number of times — FFmpeg will keep reading until the
    process is stopped."""
    pool = list(items)
    if shuffle:
        random.shuffle(pool)
    # 24/7 mode: repeat the pool aggressively. Each entry stays roughly a
    # video's length, so 4000 iterations covers months of streaming for a
    # typical ASMR loop and is cheaper than rebuilding the file mid-stream.
    iterations = 4000 if repeat else 1
    with dest.open("w", encoding="utf-8") as fh:
        fh.write("ffconcat version 1.0\n")
        for _ in range(iterations):
            for media in pool:
                fh.write(f"file '{_quote_ffconcat(media)}'\n")
    return dest


def _resolve_encoder(channel: Channel, available_encoders: list[str]) -> str:
    requested = channel.encoder_codec or get_settings().data.encoder.codec
    if requested in available_encoders:
        return requested
    # Fall back along a sensible priority chain.
    for cand in ("h264_nvenc", "h264_amf", "h264_qsv", "h264_videotoolbox", "libx264"):
        if cand in available_encoders:
            return cand
    return "libx264"


def _build_ffmpeg_command(
    channel: Channel,
    concat_path: Path,
    audio_overlay_path: Optional[Path],
    encoder: str,
    ffmpeg_bin: str,
) -> list[str]:
    s = get_settings().data
    width = channel.width or s.streaming.width
    height = channel.height or s.streaming.height
    fps = channel.fps or s.streaming.fps
    vbr = channel.video_bitrate_kbps or s.streaming.video_bitrate_kbps
    abr = channel.audio_bitrate_kbps or s.encoder.audio_bitrate_kbps
    maxrate = max(s.streaming.maxrate_kbps, vbr + 500)
    bufsize = max(s.streaming.bufsize_kbps, vbr * 2)
    keyint = max(2, int(s.encoder.keyint_seconds * fps))

    stream_key = decrypt(channel.stream_key_encrypted)
    target = channel.rtmp_url.rstrip("/")
    if stream_key:
        target = f"{target}/{stream_key}"

    cmd: list[str] = [
        ffmpeg_bin,
        "-hide_banner", "-nostdin", "-loglevel", "info",
        "-progress", "-",
        # Input 0: looping concatenated playlist
        "-fflags", "+genpts",
        "-re",
        "-f", "concat", "-safe", "0", "-i", str(concat_path),
    ]
    if audio_overlay_path is not None:
        cmd += ["-stream_loop", "-1", "-i", str(audio_overlay_path)]

    cmd += [
        "-vf", f"scale={width}:{height}:flags=lanczos,fps={fps},format=yuv420p",
    ]

    # Audio filter chain.
    audio_filter = ""
    if s.streaming.loudnorm:
        audio_filter = "loudnorm=I=-16:LRA=11:TP=-1.5"
    if audio_overlay_path is not None:
        # Replace original audio with overlay (looped).
        cmd += ["-map", "0:v:0", "-map", "1:a:0"]
        if audio_filter:
            cmd += ["-af", audio_filter]
    else:
        cmd += ["-map", "0:v:0", "-map", "0:a:0?"]
        if audio_filter:
            cmd += ["-af", audio_filter]

    # Video codec settings vary slightly per encoder family.
    preset = channel.preset or s.encoder.preset
    if encoder.endswith("_nvenc"):
        cmd += [
            "-c:v", encoder, "-preset", preset, "-rc:v", "cbr", "-tune", "ll",
            "-b:v", f"{vbr}k", "-maxrate", f"{maxrate}k", "-bufsize", f"{bufsize}k",
            "-g", str(keyint), "-bf", "2",
        ]
    elif encoder.endswith("_amf"):
        cmd += [
            "-c:v", encoder, "-quality", "speed", "-rc", "cbr",
            "-b:v", f"{vbr}k", "-maxrate", f"{maxrate}k", "-bufsize", f"{bufsize}k",
            "-g", str(keyint),
        ]
    elif encoder.endswith("_qsv"):
        cmd += [
            "-c:v", encoder, "-preset", "veryfast",
            "-b:v", f"{vbr}k", "-maxrate", f"{maxrate}k", "-bufsize", f"{bufsize}k",
            "-g", str(keyint),
        ]
    else:
        cmd += [
            "-c:v", encoder, "-preset", preset,
            "-b:v", f"{vbr}k", "-maxrate", f"{maxrate}k", "-bufsize", f"{bufsize}k",
            "-g", str(keyint), "-bf", "2",
        ]

    cmd += [
        "-c:a", s.encoder.audio_codec, "-b:a", f"{abr}k",
        "-ar", str(s.encoder.audio_sample_rate),
        "-pix_fmt", s.encoder.pix_fmt,
        "-f", "flv", target,
    ]
    return cmd


class ChannelStream:
    """Supervises a single FFmpeg process for one channel."""

    def __init__(
        self,
        channel: Channel,
        media_items: list[str],
        audio_overlay_items: list[str],
        playlist_mode: PlaylistMode,
        ffmpeg_bin: str,
        available_encoders: list[str],
        on_metrics: ProgressCallback,
        on_status: StatusCallback,
    ) -> None:
        self.channel = channel
        self._media = [m for m in media_items if Path(m).exists() or _is_remote_url(m)]
        self._audio_overlay = [m for m in audio_overlay_items if Path(m).exists()]
        self._mode = playlist_mode
        self._ffmpeg = ffmpeg_bin
        self._encoders = available_encoders
        self._on_metrics = on_metrics
        self._on_status = on_status

        self._proc: Optional[subprocess.Popen] = None
        self._supervisor: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self._pause = threading.Event()
        self._concat_path: Optional[Path] = None
        self._session_id: Optional[int] = None
        self.metrics = StreamMetrics(channel_id=channel.id)
        self._reconnect_attempts = 0
        self._lock = threading.Lock()

    # --- public API ---------------------------------------------------

    def start(self) -> None:
        if self._supervisor and self._supervisor.is_alive():
            return
        if not self._media:
            self._on_status(self.channel.id, ChannelStatus.ERROR, "Playlist is empty.")
            set_channel_status(self.channel.id, ChannelStatus.ERROR)
            return
        self._stop.clear()
        self._pause.clear()
        self._supervisor = threading.Thread(
            target=self._run, name=f"channel-{self.channel.id}", daemon=True,
        )
        self._supervisor.start()

    def stop(self, timeout: float = 8.0) -> None:
        self._stop.set()
        self._terminate_proc(graceful=True)
        if self._supervisor:
            self._supervisor.join(timeout=timeout)
        self._cleanup_temp()

    def pause(self) -> None:
        # FFmpeg has no real "pause" for live streams, so pause = stop+mark.
        self._pause.set()
        self._terminate_proc(graceful=True)
        self._on_status(self.channel.id, ChannelStatus.PAUSED, "Paused.")
        set_channel_status(self.channel.id, ChannelStatus.PAUSED)

    def resume(self) -> None:
        if self._pause.is_set():
            self._pause.clear()
            self.start()

    def restart(self) -> None:
        self._terminate_proc(graceful=True)

    def is_running(self) -> bool:
        return self._supervisor is not None and self._supervisor.is_alive() and not self._stop.is_set()

    # --- internals ----------------------------------------------------

    def _run(self) -> None:
        s = get_settings().data
        backoff = s.streaming.reconnect_delay_seconds
        max_attempts = s.streaming.max_reconnect_attempts
        encoder = _resolve_encoder(self.channel, self._encoders)
        self.metrics.encoder = encoder
        self.metrics.target = self.channel.rtmp_url

        while not self._stop.is_set():
            self._reconnect_attempts += 1
            if max_attempts and self._reconnect_attempts > max_attempts:
                self._on_status(self.channel.id, ChannelStatus.ERROR,
                                f"Exceeded {max_attempts} reconnect attempts.")
                set_channel_status(self.channel.id, ChannelStatus.ERROR, stopped=True)
                return
            try:
                self._spawn_once(encoder)
            except FileNotFoundError as exc:
                self._on_status(self.channel.id, ChannelStatus.ERROR, f"FFmpeg missing: {exc}")
                set_channel_status(self.channel.id, ChannelStatus.ERROR, stopped=True)
                return
            except Exception as exc:  # noqa: BLE001
                log.exception("Stream %s crashed: %s", self.channel.name, exc)
                self._on_status(self.channel.id, ChannelStatus.ERROR, str(exc))

            if self._stop.is_set() or self._pause.is_set():
                break
            if not self.channel.auto_reconnect:
                break

            self._on_status(self.channel.id, ChannelStatus.RECONNECTING,
                            f"Reconnecting in {backoff}s (attempt {self._reconnect_attempts}).")
            set_channel_status(self.channel.id, ChannelStatus.RECONNECTING)
            wait = min(backoff * (2 ** min(self._reconnect_attempts - 1, 5)), 60)
            for _ in range(int(wait * 10)):
                if self._stop.is_set():
                    break
                time.sleep(0.1)

        set_channel_status(self.channel.id, ChannelStatus.OFFLINE, stopped=True)
        self._on_status(self.channel.id, ChannelStatus.OFFLINE, "Stream stopped.")

    def _spawn_once(self, encoder: str) -> None:
        self._cleanup_temp()
        tmp = Path(tempfile.mkdtemp(prefix=f"asmr-{self.channel.id}-", dir=str(APP_DIRS.temp)))
        self._concat_path = _build_concat_file(
            items=self._media,
            shuffle=self._mode in (PlaylistMode.SHUFFLE, PlaylistMode.RANDOM_SMART),
            repeat=self._mode != PlaylistMode.REPEAT_ONE,
            dest=tmp / "playlist.txt",
        )
        audio_overlay_path = None
        if self._audio_overlay:
            audio_overlay_path = tmp / "audio.txt"
            with audio_overlay_path.open("w", encoding="utf-8") as fh:
                fh.write("ffconcat version 1.0\n")
                for m in self._audio_overlay:
                    fh.write(f"file '{_quote_ffconcat(m)}'\n")

        cmd = _build_ffmpeg_command(
            self.channel, self._concat_path, audio_overlay_path, encoder, self._ffmpeg,
        )
        log.info("[%s] launching: %s", self.channel.name,
                 " ".join(shlex.quote(c) for c in cmd))

        self._session_id = start_session(self.channel.id).id
        self._on_status(self.channel.id, ChannelStatus.STARTING, "Starting FFmpeg.")
        set_channel_status(self.channel.id, ChannelStatus.STARTING, started=True)

        creationflags = 0
        startupinfo = None
        if os.name == "nt":
            creationflags = 0x08000000  # CREATE_NO_WINDOW
            startupinfo = subprocess.STARTUPINFO()  # type: ignore[attr-defined]
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW  # type: ignore[attr-defined]

        self._proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            stdin=subprocess.DEVNULL,
            text=True,
            bufsize=1,
            creationflags=creationflags,
            startupinfo=startupinfo,
        )

        # Spawn stderr reader so we don't deadlock on a full pipe buffer.
        stderr_thread = threading.Thread(
            target=self._consume_stderr, name=f"channel-{self.channel.id}-stderr",
            daemon=True,
        )
        stderr_thread.start()

        self._on_status(self.channel.id, ChannelStatus.LIVE, "Streaming.")
        set_channel_status(self.channel.id, ChannelStatus.LIVE)
        self.metrics.started_at = _dt.datetime.now(_dt.timezone.utc)

        assert self._proc.stdout is not None
        for raw in self._proc.stdout:
            line = raw.strip()
            if not line:
                continue
            m = _PROGRESS_RE.match(line)
            if m:
                key, val = m.group("key"), m.group("val").strip()
                self._update_metric(key, val)
            if line == "progress=end":
                break

        rc = self._proc.wait()
        end_session(
            self._session_id,
            final_status="stopped" if self._stop.is_set() else f"exit_{rc}",
            avg_bitrate=self.metrics.bitrate_kbps,
            dropped=self.metrics.dropped_frames,
            total=self.metrics.frame,
        )

        if rc == 0 and (self._stop.is_set() or self._pause.is_set()):
            return
        if rc != 0:
            raise RuntimeError(f"FFmpeg exited with code {rc}")

    def _consume_stderr(self) -> None:
        if not self._proc or not self._proc.stderr:
            return
        for line in self._proc.stderr:
            line = line.rstrip()
            if not line:
                continue
            # FFmpeg writes its rolling stats lines like:
            #   frame= 1234 fps= 30 q=23.0 size=...
            self._parse_stat_line(line)
            log.debug("[%s] %s", self.channel.name, line)

    def _parse_stat_line(self, line: str) -> None:
        drop = _DROP_RE.search(line)
        if drop:
            try:
                self.metrics.dropped_frames = int(drop.group(1))
            except ValueError:
                pass
        fps = _FPS_RE.search(line)
        if fps:
            try:
                self.metrics.fps = float(fps.group(1))
            except ValueError:
                pass
        br = _BITRATE_RE.search(line)
        if br:
            try:
                self.metrics.bitrate_kbps = float(br.group(1))
            except ValueError:
                pass
        spd = _SPEED_RE.search(line)
        if spd:
            try:
                self.metrics.speed = float(spd.group(1))
            except ValueError:
                pass
        self.metrics.last_update = _dt.datetime.now(_dt.timezone.utc)
        self._on_metrics(self.metrics)

    def _update_metric(self, key: str, val: str) -> None:
        try:
            if key == "frame":
                self.metrics.frame = int(val)
            elif key == "fps":
                self.metrics.fps = float(val)
            elif key == "bitrate":
                m = re.match(r"([\d.]+)kbits/s", val)
                if m:
                    self.metrics.bitrate_kbps = float(m.group(1))
            elif key == "drop_frames":
                self.metrics.dropped_frames = int(val)
            elif key == "out_time_ms":
                self.metrics.time_seconds = int(val) / 1_000_000
            elif key == "speed":
                m2 = re.match(r"([\d.]+)x", val)
                if m2:
                    self.metrics.speed = float(m2.group(1))
        except ValueError:
            return
        self.metrics.last_update = _dt.datetime.now(_dt.timezone.utc)
        self._on_metrics(self.metrics)

    def _terminate_proc(self, graceful: bool) -> None:
        proc = self._proc
        if not proc:
            return
        if proc.poll() is not None:
            return
        try:
            if graceful:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
            else:
                proc.kill()
        except (ProcessLookupError, OSError):
            pass

    def _cleanup_temp(self) -> None:
        if self._concat_path:
            try:
                tmp_dir = self._concat_path.parent
                if tmp_dir.exists():
                    shutil.rmtree(tmp_dir, ignore_errors=True)
            finally:
                self._concat_path = None


class StreamEngine:
    """Process-wide singleton that owns every active :class:`ChannelStream`."""

    def __init__(self) -> None:
        self._streams: dict[int, ChannelStream] = {}
        self._encoders_cache: list[str] = []
        self._lock = threading.RLock()
        self._metrics_listeners: list[Callable[[StreamMetrics], None]] = []
        self._status_listeners: list[StatusCallback] = []

    def set_available_encoders(self, encoders: list[str]) -> None:
        self._encoders_cache = list(encoders)

    def subscribe_metrics(self, cb: Callable[[StreamMetrics], None]) -> None:
        self._metrics_listeners.append(cb)

    def unsubscribe_metrics(self, cb: Callable[[StreamMetrics], None]) -> None:
        try:
            self._metrics_listeners.remove(cb)
        except ValueError:
            pass

    def subscribe_status(self, cb: StatusCallback) -> None:
        self._status_listeners.append(cb)

    def unsubscribe_status(self, cb: StatusCallback) -> None:
        try:
            self._status_listeners.remove(cb)
        except ValueError:
            pass

    def _dispatch_metrics(self, m: StreamMetrics) -> None:
        for cb in list(self._metrics_listeners):
            try:
                cb(m)
            except Exception:  # noqa: BLE001
                continue

    def _dispatch_status(self, channel_id: int, status: ChannelStatus, message: str) -> None:
        for cb in list(self._status_listeners):
            try:
                cb(channel_id, status, message)
            except Exception:  # noqa: BLE001
                continue

    def is_running(self, channel_id: int) -> bool:
        with self._lock:
            s = self._streams.get(channel_id)
            return s is not None and s.is_running()

    def active_channel_ids(self) -> list[int]:
        with self._lock:
            return [cid for cid, s in self._streams.items() if s.is_running()]

    def metrics_for(self, channel_id: int) -> Optional[StreamMetrics]:
        with self._lock:
            s = self._streams.get(channel_id)
            return s.metrics if s else None

    def start(self, channel: Channel, video_items: list[str], audio_items: list[str],
              playlist_mode: PlaylistMode) -> None:
        ffmpeg_bin = discover_ffmpeg()
        if not ffmpeg_bin:
            self._dispatch_status(channel.id, ChannelStatus.ERROR, "FFmpeg not found.")
            set_channel_status(channel.id, ChannelStatus.ERROR)
            return
        with self._lock:
            existing = self._streams.get(channel.id)
            if existing and existing.is_running():
                return
            stream = ChannelStream(
                channel=channel,
                media_items=video_items,
                audio_overlay_items=audio_items,
                playlist_mode=playlist_mode,
                ffmpeg_bin=ffmpeg_bin,
                available_encoders=self._encoders_cache,
                on_metrics=self._dispatch_metrics,
                on_status=self._dispatch_status,
            )
            self._streams[channel.id] = stream
            stream.start()

    def stop(self, channel_id: int) -> None:
        with self._lock:
            stream = self._streams.get(channel_id)
        if stream:
            stream.stop()

    def stop_all(self) -> None:
        with self._lock:
            streams = list(self._streams.values())
        for s in streams:
            s.stop()

    def restart(self, channel_id: int) -> None:
        with self._lock:
            stream = self._streams.get(channel_id)
        if stream:
            stream.restart()

    def pause(self, channel_id: int) -> None:
        with self._lock:
            stream = self._streams.get(channel_id)
        if stream:
            stream.pause()

    def resume(self, channel_id: int) -> None:
        with self._lock:
            stream = self._streams.get(channel_id)
        if stream:
            stream.resume()


_ENGINE: Optional[StreamEngine] = None


def get_engine() -> StreamEngine:
    global _ENGINE
    if _ENGINE is None:
        _ENGINE = StreamEngine()
    return _ENGINE


def start_channel(channel_id: int) -> None:
    """Convenience wrapper that loads playlist + audio overlay then starts."""
    from app.database.repositories import get_channel, get_or_create_default_playlist, list_playlist_items
    ch = get_channel(channel_id)
    if ch is None:
        return
    video_pl = get_or_create_default_playlist(channel_id, audio=False)
    audio_pl = get_or_create_default_playlist(channel_id, audio=True)
    video_items = [i.media_path for i in list_playlist_items(video_pl.id) if i.enabled]
    audio_items = [i.media_path for i in list_playlist_items(audio_pl.id) if i.enabled]
    get_engine().start(ch, video_items, audio_items, video_pl.mode)


def stop_channel(channel_id: int) -> None:
    get_engine().stop(channel_id)
