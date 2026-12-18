"""Database backup, restore and periodic automatic backup."""
from __future__ import annotations

import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_INTERVAL_HOURS, FILE_PATHS, ensure_directories
from utils.database import db_manager
from utils.logger import log_error, log_system_event

BACKUP_PREFIX = "library_backup_"
REQUIRED_TABLES = {"user", "book", "user_book"}


class BackupService:
    """Creates and restores SQLite backups stored in data/backup."""

    def __init__(self) -> None:
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def create_backup(self) -> str | None:
        try:
            ensure_directories()
            path = os.path.join(FILE_PATHS["backup_dir"],
                                f"{BACKUP_PREFIX}{datetime.now():%Y%m%d_%H%M%S}.db")
            source = sqlite3.connect(db_manager.db_path)
            try:
                target = sqlite3.connect(path)
                try:
                    source.backup(target)
                finally:
                    target.close()
            finally:
                source.close()
        except (sqlite3.Error, OSError) as exc:
            log_error("create_backup", str(exc))
            return None
        log_system_event("BACKUP", f"backup created: {path}")
        return path

    def list_backups(self) -> list[str]:
        ensure_directories()
        try:
            names = os.listdir(FILE_PATHS["backup_dir"])
        except OSError as exc:
            log_error("list_backups", str(exc))
            return []
        paths = [os.path.join(FILE_PATHS["backup_dir"], name) for name in names
                 if name.startswith(BACKUP_PREFIX) and name.endswith((".db", ".sql"))]
        return sorted(paths)

    def restore_backup(self, backup_path: str) -> tuple[bool, str]:
        if not backup_path or not os.path.isfile(backup_path):
            return False, "Backup file not found."
        safety_copy = self.create_backup()
        try:
            source = sqlite3.connect(backup_path)
            try:
                tables = {row[0] for row in source.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'")}
                if not REQUIRED_TABLES <= tables:
                    return False, "The selected file is not a valid library backup."
                target = sqlite3.connect(db_manager.db_path)
                try:
                    source.backup(target)
                finally:
                    target.close()
            finally:
                source.close()
        except (sqlite3.Error, OSError) as exc:
            log_error("restore_backup", str(exc))
            return False, "Restore failed. Please check the backup file."
        db_manager.reconnect()
        log_system_event("RESTORE", f"database restored from {backup_path}")
        note = f" A safety copy was saved to {safety_copy}." if safety_copy else ""
        return True, f"Database restored from {os.path.basename(backup_path)}.{note}"

    def start_periodic_backup(self, interval_hours: float = BACKUP_INTERVAL_HOURS) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        interval_seconds = max(1.0, float(interval_hours)) * 3600

        def _loop() -> None:
            while not self._stop.wait(interval_seconds):
                self.create_backup()

        self._thread = threading.Thread(target=_loop, name="periodic-backup", daemon=True)
        self._thread.start()
        log_system_event("BACKUP_SCHEDULE", f"automatic backup every {interval_hours} hour(s)")

    def stop_periodic_backup(self) -> None:
        self._stop.set()


backup_service = BackupService()
