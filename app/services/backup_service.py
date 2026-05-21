"""Backup + restore + config import/export."""
from __future__ import annotations

import datetime as _dt
import json
import shutil
import threading
import zipfile
from pathlib import Path
from typing import Optional

from app.config.paths import APP_DIRS
from app.config.settings import get_settings
from app.core.logger import get_logger
from app.database.repositories import add_backup_record, list_backups

log = get_logger("backup")


def _timestamp() -> str:
    return _dt.datetime.now().strftime("%Y%m%d_%H%M%S")


class BackupService:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()

    def create_backup(self, note: str = "") -> Path:
        with self._lock:
            dest_dir = APP_DIRS.backup
            dest_dir.mkdir(parents=True, exist_ok=True)
            zip_path = dest_dir / f"asmr_backup_{_timestamp()}.zip"
            db_path = APP_DIRS.database / "asmr_broadcaster.db"
            cfg_path = APP_DIRS.config / "config.json"
            with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
                if db_path.exists():
                    zf.write(db_path, arcname="database/asmr_broadcaster.db")
                if cfg_path.exists():
                    zf.write(cfg_path, arcname="config/config.json")
                themes_dir = APP_DIRS.themes
                if themes_dir.exists():
                    for p in themes_dir.rglob("*"):
                        if p.is_file():
                            zf.write(p, arcname=f"themes/{p.relative_to(themes_dir)}")
                zf.writestr("backup_meta.json", json.dumps({
                    "created_at": _dt.datetime.now(_dt.timezone.utc).isoformat(),
                    "note": note,
                }, indent=2))
            size = zip_path.stat().st_size
            add_backup_record(str(zip_path), size, note)
            log.info("Backup created: %s (%.1f KB)", zip_path, size / 1024)
            return zip_path

    def restore_backup(self, archive: Path) -> None:
        with self._lock:
            tmp = APP_DIRS.temp / f"restore_{_timestamp()}"
            tmp.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(archive) as zf:
                zf.extractall(tmp)
            db_src = tmp / "database" / "asmr_broadcaster.db"
            cfg_src = tmp / "config" / "config.json"
            if db_src.exists():
                shutil.copy2(db_src, APP_DIRS.database / "asmr_broadcaster.db")
            if cfg_src.exists():
                shutil.copy2(cfg_src, APP_DIRS.config / "config.json")
                # Reload settings into memory.
                get_settings().load()
            themes_src = tmp / "themes"
            if themes_src.exists():
                for p in themes_src.rglob("*"):
                    if p.is_file():
                        rel = p.relative_to(themes_src)
                        target = APP_DIRS.themes / rel
                        target.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(p, target)
            shutil.rmtree(tmp, ignore_errors=True)
            log.info("Backup restored from %s", archive)

    def export_config(self, dest: Path) -> Path:
        dest.write_text(get_settings().data.model_dump_json(indent=2), encoding="utf-8")
        return dest

    def import_config(self, src: Path) -> None:
        from app.config.settings import AppSettings
        data = AppSettings(**json.loads(src.read_text(encoding="utf-8")))
        get_settings().replace(data)

    def list_backups(self):
        return list_backups()

    def start_auto_backup(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._auto_loop, daemon=True, name="auto-backup")
        self._thread.start()

    def stop_auto_backup(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2)

    def _auto_loop(self) -> None:
        while not self._stop.is_set():
            s = get_settings().data
            if not s.auto_backup_enabled:
                self._stop.wait(60)
                continue
            try:
                self.create_backup(note="auto")
            except Exception as exc:  # noqa: BLE001
                log.exception("Auto backup failed: %s", exc)
            self._stop.wait(max(60, s.auto_backup_interval_hours * 3600))


_SVC: Optional[BackupService] = None


def get_backup_service() -> BackupService:
    global _SVC
    if _SVC is None:
        _SVC = BackupService()
    return _SVC
