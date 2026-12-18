"""Database backup, restore and periodic automatic backups."""
import glob
import os
import sqlite3
import threading
import time
from datetime import datetime

from config.settings import BACKUP_INTERVAL_HOURS, FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_operation, log_system_event

BACKUP_PATTERN = "library_backup_*.db"
CHECK_INTERVAL_SECONDS = 60


def _copy_database(source_path, target_path):
    source = sqlite3.connect(source_path, timeout=10)
    target = sqlite3.connect(target_path, timeout=10)
    try:
        source.backup(target)
    finally:
        target.close()
        source.close()


class BackupService:
    """Creates, lists and restores SQLite backups under data/backup."""

    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None

    def backup_database(self):
        """Create a timestamped backup. Returns the backup path, or None on failure."""
        source = db_manager.db_path
        try:
            if not os.path.isfile(source):
                raise FileNotFoundError(f"Database file not found: {source}")
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            name = f"library_backup_{datetime.now():%Y%m%d_%H%M%S}.db"
            target = os.path.join(FILE_PATHS["backup_dir"], name)
            _copy_database(source, target)
            log_operation("BACKUP", "system", f"created {target}")
            return target
        except (OSError, sqlite3.Error) as exc:
            log_error("BACKUP", str(exc))
            return None

    def _is_valid_backup(self, path):
        conn = None
        try:
            conn = sqlite3.connect(path, timeout=5)
            row = conn.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'user'").fetchone()
            return row is not None
        except sqlite3.Error:
            return False
        finally:
            if conn is not None:
                conn.close()

    def restore_database(self, backup_path):
        """Restore the database from a backup file. Returns True on success, otherwise False."""
        try:
            if not backup_path or not os.path.isfile(backup_path):
                raise FileNotFoundError(f"Backup file not found: {backup_path}")
            if not self._is_valid_backup(backup_path):
                log_error("RESTORE", f"invalid backup file: {backup_path}")
                return False
            self.backup_database()  # safety snapshot of the current data
            db_manager.close_all()
            _copy_database(backup_path, db_manager.db_path)
            log_system_event("RESTORE", f"database restored from {backup_path}")
            return True
        except (OSError, sqlite3.Error) as exc:
            log_error("RESTORE", str(exc))
            return False

    def list_backups(self):
        try:
            paths = glob.glob(os.path.join(FILE_PATHS["backup_dir"], BACKUP_PATTERN))
        except OSError:
            return []
        return sorted(paths, reverse=True)

    def _latest_backup_age_hours(self):
        backups = self.list_backups()
        if not backups:
            return None
        try:
            return (time.time() - os.path.getmtime(backups[0])) / 3600
        except OSError:
            return None

    def _run_periodic(self, interval_hours):
        while not self._stop_event.is_set():
            age = self._latest_backup_age_hours()
            if age is None or age >= interval_hours:
                self.backup_database()
            self._stop_event.wait(CHECK_INTERVAL_SECONDS)

    def start_periodic_backup(self, interval_hours=BACKUP_INTERVAL_HOURS):
        """Start a daemon thread that creates a backup whenever the newest one is too old."""
        if self._thread is not None and self._thread.is_alive():
            return self._thread
        self._thread = threading.Thread(
            target=self._run_periodic, args=(interval_hours,), name="periodic-backup", daemon=True
        )
        self._thread.start()
        return self._thread

    def stop_periodic_backup(self):
        self._stop_event.set()


backup_service = BackupService()
