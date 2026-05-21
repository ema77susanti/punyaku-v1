"""Smoke tests — verify the application bootstraps without errors."""
from __future__ import annotations

import os
import sys
from pathlib import Path

# Ensure imports work regardless of the working directory used by CI.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# Force the offscreen Qt platform for headless CI environments.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def test_paths_and_db_initialise(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    from app.config import paths
    monkeypatch.setattr(paths, "_ROOT", tmp_path, raising=False)
    monkeypatch.setattr(paths, "APP_DIRS", paths._AppDirs(
        root=tmp_path,
        logs=tmp_path / "logs",
        database=tmp_path / "database",
        config=tmp_path / "config",
        themes=tmp_path / "themes",
        assets=tmp_path / "assets",
        temp=tmp_path / "temp",
        cache=tmp_path / "cache",
        backup=tmp_path / "backup",
        ffmpeg=tmp_path / "ffmpeg",
        media=tmp_path / "media",
        thumbnails=tmp_path / "thumbnails",
        secrets=tmp_path / ".secrets",
    ))
    paths.ensure_directories()

    # Re-import db with patched paths.
    from app.database import db
    db._engine = None
    db._SessionLocal = None
    db.init_db()
    with db.session_scope() as s:
        assert s is not None


def test_crypto_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    from app.core import crypto
    encoded = crypto.encrypt("super-secret-key")
    assert encoded.startswith("enc::")
    assert crypto.decrypt(encoded) == "super-secret-key"
    assert crypto.mask(encoded, visible=3) != "super-secret-key"


def test_license_generation_and_validation():
    from app.services.license_service import LicenseService, generate_license
    from app.core.crypto import stable_device_id
    import datetime as _dt

    svc = LicenseService()
    key = generate_license(stable_device_id(),
                           _dt.date.today() + _dt.timedelta(days=30),
                           ["core", "premium"])
    info = svc.activate(key)
    assert info.valid
    assert "core" in (info.features or [])
    svc.deactivate()


def test_main_window_builds():
    """Build the entire UI in offscreen mode and navigate every page."""
    from PySide6.QtWidgets import QApplication
    from app.core.logger import configure_logging
    from app.config.paths import ensure_directories
    from app.database.db import init_db

    ensure_directories()
    configure_logging(debug=False)
    init_db()

    from app.ui.theme import apply_theme
    from app.ui.main_window import MainWindow

    app = QApplication.instance() or QApplication(sys.argv)
    apply_theme(app, "cyberpunk")
    window = MainWindow()
    window.show()
    for key in list(window._pages.keys()):
        window._navigate(key)
    window.close()


def test_ffmpeg_detection_does_not_raise():
    from app.core.ffmpeg_detector import detect_status
    status = detect_status()
    assert hasattr(status, "installed")
