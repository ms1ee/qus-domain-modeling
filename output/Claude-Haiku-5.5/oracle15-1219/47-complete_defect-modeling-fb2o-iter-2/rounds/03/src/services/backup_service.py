"""Database backup, restore and periodic automatic backups."""

import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_DIR, BACKUP_INTERVAL_SECONDS
from services.auth_service import auth_service
from utils.database import db_manager, init_database
from utils.logger import log_error, log_operation


class BackupService:
    """Creates and restores SQLite backups stored in data/backup."""

    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None
        self._lock = threading.Lock()

    @staticmethod
    def _copy_database(source_path: str, target_path: str) -> None:
        if not os.path.isfile(source_path):
            raise FileNotFoundError(f"Database file not found: {source_path}")
        source = sqlite3.connect(source_path)
        target = sqlite3.connect(target_path)
        try:
            source.backup(target)
        finally:
            target.close()
            source.close()

    def backup_database(self):
        """Write a timestamped backup file. Returns its path or None on failure."""
        try:
            os.makedirs(BACKUP_DIR, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            path = os.path.join(BACKUP_DIR, f"library_backup_{stamp}.db")
            self._copy_database(db_manager.db_path, path)
            log_operation("backup", auth_service.operator_id(), f"created {path}")
            return path
        except (OSError, sqlite3.Error) as exc:
            log_error("backup", str(exc))
            return None

    def list_backups(self) -> list:
        return sorted(glob.glob(os.path.join(BACKUP_DIR, "library_backup_*.db")))

    def restore_database(self, backup_path) -> bool:
        """Replace the live database with a backup file. A safety backup is taken first."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("restore", f"backup file not found: {backup_path}")
            return False
        try:
            check = sqlite3.connect(backup_path)
            try:
                tables = check.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
            finally:
                check.close()
            if not tables:
                log_error("restore", f"backup has no tables: {backup_path}")
                return False
            self.backup_database()
            self._copy_database(backup_path, db_manager.db_path)
            init_database()
            log_operation("restore", auth_service.operator_id(), f"restored from {backup_path}")
            return True
        except (OSError, sqlite3.Error) as exc:
            log_error("restore", str(exc))
            return False

    def start_periodic_backup(self, interval_seconds: int = BACKUP_INTERVAL_SECONDS):
        """Start a daemon thread that backs up the database at a fixed interval."""
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return self._thread
            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._periodic_loop,
                args=(interval_seconds,),
                name="periodic-backup",
                daemon=True,
            )
            self._thread.start()
            return self._thread

    def _periodic_loop(self, interval_seconds: int) -> None:
        while not self._stop_event.wait(interval_seconds):
            self.backup_database()

    def stop_periodic_backup(self) -> None:
        self._stop_event.set()


backup_service = BackupService()
