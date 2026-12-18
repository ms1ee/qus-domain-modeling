"""Database backup, restore, and periodic automatic backup."""

import datetime
import glob
import os
import sqlite3
import threading

from config.settings import BACKUP_INTERVAL_HOURS, FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_operation

REQUIRED_TABLES = {"user", "book", "user_book"}


class BackupService:
    """Creates library_backup_*.db files and restores from them."""

    def __init__(self, backup_dir=None, interval_hours: int = BACKUP_INTERVAL_HOURS) -> None:
        self.backup_dir = backup_dir or FILE_PATHS["backup_dir"]
        self.interval_seconds = interval_hours * 3600
        self._stop_event = threading.Event()
        self._thread = None

    def create_backup(self):
        """Copy the live database into the backup directory. Returns the path or None."""
        try:
            os.makedirs(self.backup_dir, exist_ok=True)
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            path = os.path.join(self.backup_dir, f"library_backup_{stamp}.db")
            dest = sqlite3.connect(path)
            try:
                with db_manager.connection() as src:
                    src.backup(dest)
            finally:
                dest.close()
            log_operation("backup", "system", f"created {path}")
            return path
        except Exception as exc:  # backups must never crash the program
            log_error("backup", str(exc))
            return None

    def list_backups(self) -> list:
        """Sorted list of backup file paths (oldest first)."""
        return sorted(glob.glob(os.path.join(self.backup_dir, "library_backup_*.db")))

    def restore_backup(self, backup_path: str) -> bool:
        """Restore the live database from a backup file. A safety backup is taken first."""
        if not os.path.isfile(backup_path):
            log_error("restore", f"backup file not found: {backup_path}")
            return False
        src = None
        try:
            src = sqlite3.connect(backup_path)
            tables = {row[0] for row in src.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            if not REQUIRED_TABLES <= tables:
                log_error("restore", f"backup is missing required tables: {backup_path}")
                return False
            self.create_backup()
            with db_manager.connection() as dest:
                src.backup(dest)
            log_operation("restore", "system", f"restored from {backup_path}")
            return True
        except Exception as exc:
            log_error("restore", str(exc))
            return False
        finally:
            if src is not None:
                src.close()

    def start_periodic_backup(self) -> None:
        """Start a daemon thread that backs up immediately and then at a fixed interval."""
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, name="auto-backup", daemon=True)
        self._thread.start()

    def _run(self) -> None:
        self.create_backup()
        while not self._stop_event.wait(self.interval_seconds):
            self.create_backup()

    def stop(self) -> None:
        self._stop_event.set()


backup_service = BackupService()
