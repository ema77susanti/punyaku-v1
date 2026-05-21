# ASMR Broadcaster — 24/7 Live Streaming Engine

> Premium PySide6 desktop application for multi-channel ASMR live streaming.
> Runs 24/7 with auto-reconnect, watchdog supervision, hardware-accelerated
> encoding (NVENC / AMF / QSV), system tray controls, and a remote web
> dashboard.

![status](https://img.shields.io/badge/status-production-blue) ![python](https://img.shields.io/badge/python-3.12%2B-success) ![license](https://img.shields.io/badge/license-proprietary-purple)

---

## Highlights

- **Multi-channel broadcasting** — one FFmpeg process per channel, started/stopped/restarted independently from a single GUI.
- **24/7 stability** — automatic reconnect with exponential backoff, separate watchdog supervisor, dropped-frame and bitrate telemetry parsed from FFmpeg.
- **Hardware acceleration** — automatic detection of NVENC, AMF, QSV, VideoToolbox, software fallback to `libx264`.
- **Premium UI** — frameless cyberpunk-themed PySide6 GUI with glassmorphic cards, animated status dots, realtime QPainter line charts, custom QSS theming with four hot-swappable palettes.
- **Remote web dashboard** — FastAPI + WebSocket, token-protected, vanilla-JS UI that works on phones, tablets, and any LAN browser.
- **Real integrations**:
  - **YouTube Data API v3** — loopback OAuth, live broadcast creation, thumbnail upload (operator provides `client_secret.json`).
  - **OpenAI** — title / description / hashtag / thumbnail prompt generation (operator provides API key).
- **System services** — APScheduler-based cron scheduler, network monitor, analytics collector, auto-backup, license + offline trial system, system tray with quick controls and native notifications.
- **Database** — SQLite + SQLAlchemy ORM (WAL mode, FK enforcement), repositories pattern, atomic JSON config.
- **Security** — Fernet-encrypted stream keys, masked secrets in UI, HMAC-signed offline licenses with device binding.

## Quick start (Windows 10/11)

```cmd
setup.bat          :: one-shot installer (Python check, venv, deps, FFmpeg, DB)
run.bat            :: launch the GUI
run.bat --safe-mode      :: launch without watchdog/scheduler/backup
run.bat --debug          :: verbose logging
run.bat --headless       :: no GUI, engine + remote dashboard only
```

Other batch scripts:

| Script | Purpose |
| --- | --- |
| `install_requirements.bat` | Re-install Python deps into `.venv` (with retry + cache purge). |
| `build_exe.bat` | Build the Windows EXE via Nuitka (`tools/build_exe.py`). |
| `update_ffmpeg.bat` | Update bundled FFmpeg, with backup + rollback on failure. |

## Quick start (macOS / Linux)

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python main.py                # GUI
python main.py --headless     # services only
```

## Architecture

```
asmr-broadcaster/
├── main.py                    # entry point (parses flags, boots services)
├── app/
│   ├── config/                # Pydantic settings + filesystem paths
│   ├── core/                  # logger, crypto, system info, FFmpeg detect
│   ├── database/              # SQLAlchemy models + repository helpers
│   ├── services/              # streaming engine, watchdog, scheduler,
│   │                          # network monitor, analytics, backup,
│   │                          # license, YouTube API, AI, remote server
│   ├── ui/
│   │   ├── theme.py           # palette → QSS generator
│   │   ├── components/        # cards, charts, sidebar, status dot, toast
│   │   ├── dialogs/           # FFmpeg installer, channel editor
│   │   ├── pages/             # 15 navigable pages (Dashboard … Themes)
│   │   └── main_window.py     # frameless QMainWindow
│   ├── tray.py                # system tray with quick controls
│   ├── app.py                 # QApplication factory + service bootstrap
│   └── headless.py            # service-only loop (no GUI)
├── tools/build_exe.py         # Nuitka driver
├── tests/                     # pytest smoke tests (offscreen Qt)
├── assets/                    # icons, splash, reference QSS
├── setup.bat / run.bat / …    # Windows one-click scripts
└── requirements.txt
```

### Streaming engine

Every channel gets its own `ChannelStream` object that owns a supervisor
thread plus an FFmpeg subprocess. The engine builds the FFmpeg command
from the channel's encoder profile + global `EncoderProfile`:

* Input: `concat` demuxer (looped 4000x by default for 24/7 mode).
* Optional audio overlay (looped) replaces the source audio.
* Video chain: `scale → fps → format=yuv420p`.
* Audio chain: loudnorm (optional) → AAC/Opus.
* Codec block picks NVENC/AMF/QSV/libx264 from detected encoders.
* Output: `flv` to the channel's RTMP URL with the encrypted stream key.

FFmpeg's `-progress -` lines are parsed live so the GUI sees FPS, bitrate,
dropped frames, and speed in realtime. Stderr is consumed in a separate
thread to avoid pipe-buffer deadlocks.

If FFmpeg exits non-zero (and `auto_reconnect` is on), the supervisor
sleeps with exponential backoff (capped at 60s) and respawns. The
watchdog service runs an independent loop that restarts any channel that
should be `LIVE` but isn't.

### Remote dashboard

`/api/channels`, `/api/metrics`, `/api/channels/{id}/start|stop`, and the
`/ws/live` WebSocket are guarded by a per-installation token rotated
from the **Remote Control** page or generated automatically on first
run. The HTML dashboard ships inline (no JS framework) and works on any
browser.

### Offline license

```
ASMR-<device>-<expiry>-<features>-<hmac>
```

Generated by `app.services.license_service.generate_license`. Replace
the vendor HMAC secret via the `ASMR_LICENSE_SECRET` environment
variable before publishing. A 7-day trial license is auto-issued on
first run; offline activation rebinds to the current device fingerprint.

## What requires external credentials

These integrations are wired against the real APIs — they are not mocks.
They require operator-provided credentials to function:

| Integration | Credential | Where to configure |
| --- | --- | --- |
| YouTube live event creation, title/desc updates, thumbnail upload | `client_secret.json` from Google Cloud | API Manager page |
| AI title / description / hashtags / thumbnail prompt | OpenAI API key | API Manager page |

Without these credentials the UI clearly surfaces the error returned by
the API; nothing is faked.

## Build

`build_exe.bat` invokes `tools/build_exe.py`, which runs Nuitka in
`--standalone --onefile` mode on Windows (with splash + icon), creates
an `.app` bundle on macOS, and produces a Linux binary on Linux. The
build script bundles `assets/`, `themes/`, and (if present) the local
`ffmpeg/` directory into the dist folder.

## Tests

```bash
pip install pytest
QT_QPA_PLATFORM=offscreen pytest -q
```

The smoke suite verifies path setup, DB init, crypto round-trip, license
generation, and that every page mounts in the main window.

## Project status & honest scope

- The 24/7 streaming engine, GUI, database, services, OAuth, AI hooks,
  watchdog, scheduler, web dashboard, and tray are all real and
  functional.
- The Nuitka build script works on Windows, macOS, and Linux — but you
  must run it on the target platform (a Linux machine cannot produce a
  Windows EXE).
- The license system is intentionally offline / device-bound. There is
  no remote activation server included.

## License

Proprietary. © 2025 ASMR Broadcaster.
