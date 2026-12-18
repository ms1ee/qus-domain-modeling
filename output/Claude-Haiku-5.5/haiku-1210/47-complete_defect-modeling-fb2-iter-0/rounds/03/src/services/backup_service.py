"""Data backup and recovery using the SQLite backup API."""

import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_INTERVAL_HOURS, FILE_PATHS, ensure_directories
from utils.database import db_manager, init_database
from utils.logger import log_error, log_operation, log_system_event


class BackupService:
    def __init__(self) -> None:
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()

    def create_backup(self) -> str | None:
        ensure_directories()
        name = f"library_backup_{datetime.now():%Y%m%d_%H%M%S_%f}.db"
        dest = os.path.join(FILE_PATHS["backup_dir"], name)
        src = None
        dst = None
        try:
            src = sqlite3.connect(db_manager.db_path, timeout=10)
            dst = sqlite3.connect(dest)
            src.backup(dst)
            log_operation("BACKUP", "system", f"created {dest}")
            return dest
        except (sqlite3.Error, OSError) as exc:
            log_error("create_backup", str(exc))
            return None
        finally:
            for conn in (dst, src):
                if conn is not None:
                    conn.close()

    def list_backups(self) -> list[str]:
        directory = FILE_PATHS["backup_dir"]
        try:
            names = [
                name for name in os.listdir(directory)
                if name.startswith("library_backup_") and name.endswith(".db")
            ]
        except OSError as exc:
            log_error("list_backups", str(exc))
            return []
        return [os.path.join(directory, name) for name in sorted(names, reverse=True)]

    def _is_valid_backup(self, path: str) -> bool:
        conn = None
        try:
            conn = sqlite3.connect(path)
            row = conn.execute(
                "SELECT COUNT(*) FROM sqlite_master WHERE type = 'table' AND name IN ('user', 'book')"
            ).fetchone()
            return row[0] == 2
        except sqlite3.Error as exc:
            log_error("restore_backup", f"invalid backup file: {exc}")
            return False
        finally:
            if conn is not None:
                conn.close()

    def restore_backup(self, backup_path) -> bool:
        if not backup_path or not os.path.isfile(backup_path):
            log_error("restore_backup", f"backup file not found: {backup_path}")
            return False
        if not self._is_valid_backup(backup_path):
            return False
        if self.create_backup() is None:
            log_error("restore_backup", "safety backup failed; restore aborted")
            return False
        src = None
        dst = None
        try:
            db_manager.close_all()
            src = sqlite3.connect(backup_path, timeout=10)
            dst = sqlite3.connect(db_manager.db_path, timeout=10)
            src.backup(dst)
        except (sqlite3.Error, OSError) as exc:
            log_error("restore_backup", str(exc))
            return False
        finally:
            for conn in (dst, src):
                if conn is not None:
                    conn.close()
        init_database(verbose=False)
        log_system_event("RESTORE", f"database restored from {backup_path}")
        return True

    def start_periodic_backup(self, interval_hours: float = BACKUP_INTERVAL_HOURS) -> None:
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop_event.clear()
            interval = max(0.01, float(interval_hours)) * 3600

            def _loop() -> None:
                while not self._stop_event.wait(interval):
                    self.create_backup()

            self._thread = threading.Thread(target=_loop, name="periodic-backup", daemon=True)
            self._thread.start()
        log_system_event("PERIODIC_BACKUP", f"started, interval {interval_hours} hour(s)")

    def stop_periodic_backup(self) -> None:
        with self._lock:
            self._stop_event.set()
            thread = self._thread
            self._thread = None
        if thread is not None and thread.is_alive():
            thread.join(timeout=2)


backup_service = BackupService()
