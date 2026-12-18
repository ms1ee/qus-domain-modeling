"""Database backup, restore and periodic automatic backup."""

import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_INTERVAL_SECONDS, FILE_PATHS
from services.auth_service import auth_service
from utils.database import db_manager, init_database
from utils.logger import log_error, log_operation, log_system_event

BACKUP_PREFIX = "library_backup_"


def _copy_database(source_path: str, target_path: str) -> None:
    source = sqlite3.connect(source_path)
    target = sqlite3.connect(target_path)
    try:
        source.backup(target)
    finally:
        target.close()
        source.close()


class BackupService:
    """Creates, lists and restores SQLite backups stored in data/backup."""

    def __init__(self) -> None:
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def create_backup(self) -> str | None:
        try:
            backup_dir = FILE_PATHS["backup_dir"]
            os.makedirs(backup_dir, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            path = os.path.join(backup_dir, f"{BACKUP_PREFIX}{stamp}.db")
            with db_manager.lock:
                _copy_database(db_manager.db_path, path)
            log_system_event("BACKUP", f"Backup created: {path}")
            return path
        except (OSError, sqlite3.Error) as exc:
            log_error("BACKUP", str(exc))
            return None

    def list_backups(self) -> list[str]:
        pattern = os.path.join(FILE_PATHS["backup_dir"], f"{BACKUP_PREFIX}*.db")
        return sorted(glob.glob(pattern), reverse=True)

    @staticmethod
    def _is_valid_sqlite(path: str) -> bool:
        conn = None
        try:
            conn = sqlite3.connect(path)
            conn.execute("SELECT name FROM sqlite_master").fetchall()
            return True
        except sqlite3.Error:
            return False
        finally:
            if conn is not None:
                conn.close()

    def restore_backup(self, backup_path: str) -> bool:
        if not backup_path or not os.path.isfile(backup_path):
            log_error("RESTORE", f"Backup file not found: {backup_path}")
            return False
        try:
            if not self._is_valid_sqlite(backup_path):
                log_error("RESTORE", f"Not a valid SQLite backup: {backup_path}")
                return False
            self.create_backup()  # Safety snapshot before overwriting current data.
            with db_manager.lock:
                db_manager.close_all()
                _copy_database(backup_path, db_manager.db_path)
            init_database()
            log_operation("RESTORE", auth_service.current_actor(), f"Restored from {backup_path}")
            return True
        except (OSError, sqlite3.Error) as exc:
            log_error("RESTORE", str(exc))
            return False

    def start_periodic_backup(self, interval: int = BACKUP_INTERVAL_SECONDS) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()

        def _loop():
            while not self._stop_event.wait(interval):
                self.create_backup()

        self._thread = threading.Thread(target=_loop, name="periodic-backup", daemon=True)
        self._thread.start()
        log_system_event("BACKUP_SCHEDULER", f"Periodic backup every {interval} seconds")

    def stop_periodic_backup(self) -> None:
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=5)
            self._thread = None


backup_service = BackupService()
