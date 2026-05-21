"""ASMR Broadcaster — entry point.

Launches the PySide6 GUI application, the background services, the watchdog,
the system tray, and the optional FastAPI remote control server.
"""
from __future__ import annotations

import argparse
import os
import sys
import traceback
from pathlib import Path

# Ensure repo root on sys.path for frozen / direct invocations.
ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _install_excepthook() -> None:
    """Route uncaught exceptions to our logger before re-raising."""
    from app.core.logger import get_logger

    log = get_logger("uncaught")

    def hook(exc_type, exc, tb):  # noqa: ANN001
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc, tb)
            return
        log.error("Uncaught exception: %s", "".join(traceback.format_exception(exc_type, exc, tb)))

    sys.excepthook = hook


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser("asmr-broadcaster")
    p.add_argument("--safe-mode", action="store_true", help="Disable third-party services on startup.")
    p.add_argument("--debug", action="store_true", help="Verbose logging.")
    p.add_argument("--headless", action="store_true", help="Run engine + remote server only (no GUI).")
    p.add_argument("--no-remote", action="store_true", help="Disable remote web dashboard.")
    return p.parse_args()


def main() -> int:
    args = _parse_args()

    # Configure environment before importing Qt heavy modules.
    if args.debug:
        os.environ["ASMR_DEBUG"] = "1"

    from app.config.paths import ensure_directories
    ensure_directories()

    from app.core.logger import configure_logging, get_logger
    configure_logging(debug=args.debug)
    _install_excepthook()
    log = get_logger("main")
    log.info("Starting ASMR Broadcaster (safe_mode=%s, headless=%s)", args.safe_mode, args.headless)

    from app.database.db import init_db
    init_db()

    if args.headless:
        from app.headless import run_headless
        return run_headless(safe_mode=args.safe_mode, enable_remote=not args.no_remote)

    from app.app import run_gui
    return run_gui(safe_mode=args.safe_mode, enable_remote=not args.no_remote)


if __name__ == "__main__":
    raise SystemExit(main())
