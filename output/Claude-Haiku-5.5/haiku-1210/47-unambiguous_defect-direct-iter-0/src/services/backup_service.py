"""Data backup and recovery using SQLite's online backup API."""
import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import FILE_PATHS, BACKUP_INTERVAL_SECONDS
from utils.database import db_manager
from utils.logger import log_error, log_operation, log_system_event


class BackupService:
    """Creates, lists, restores and periodically schedules database backups."""

    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None
        self._lock = threading.Lock()

    @staticmethod
    def _copy_database(source_path, target_path):
        source = sqlite3.connect(source_path, timeout=10)
        target = sqlite3.connect(target_path, timeout=10)
        try:
            source.backup(target)
        finally:
            target.close()
            source.close()

    def backup_database(self, backup_dir=None):
        """Write a library_backup_*.db file. Returns the file path, or None on failure."""
        target_dir = backup_dir or FILE_PATHS["backup_dir"]
        try:
            db_path = db_manager.db_path
            if not os.path.isfile(db_path):
                raise FileNotFoundError(f"Database file not found: {db_path}")
            os.makedirs(target_dir, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            target = os.path.join(target_dir, f"library_backup_{stamp}.db")
            self._copy_database(db_path, target)
            log_operation("BACKUP", "SYSTEM", f"saved {target}")
            return target
        except (OSError, sqlite3.Error) as exc:
            log_error("backup", str(exc))
            return None

    def _is_valid_backup(self, path):
        connection = None
        try:
            connection = sqlite3.connect(path, timeout=5)
            names = {row[0] for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()}
            return {"user", "book", "user_book"}.issubset(names)
        except sqlite3.Error:
            return False
        finally:
            if connection is not None:
                connection.close()

    def restore_database(self, backup_path):
        """Replace the live database with a backup. A safety backup is taken first."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("restore", f"backup file not found: {backup_path}")
            return False
        try:
            if not self._is_valid_backup(backup_path):
                log_error("restore", f"not a valid library backup: {backup_path}")
                return False
            self.backup_database()
            db_manager.close_all()
            self._copy_database(backup_path, db_manager.db_path)
            db_manager.close_all()
            log_operation("RESTORE", "SYSTEM", f"restored from {backup_path}")
            return True
        except (OSError, sqlite3.Error) as exc:
            log_error("restore", str(exc))
            return False

    def list_backups(self, backup_dir=None):
        directory = backup_dir or FILE_PATHS["backup_dir"]
        try:
            return sorted(glob.glob(os.path.join(directory, "library_backup_*.db")), reverse=True)
        except OSError as exc:
            log_error("list_backups", str(exc))
            return []

    def start_periodic_backup(self, interval_seconds=None):
        """Start a background thread that backs up periodically. Returns False if already running."""
        interval = interval_seconds or BACKUP_INTERVAL_SECONDS
        with self._lock:
            if self.is_periodic_running():
                return False
            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._run_periodic, args=(interval,), daemon=True, name="periodic-backup"
            )
            self._thread.start()
        log_system_event("BACKUP_SCHEDULE", f"periodic backup every {interval} seconds")
        return True

    def _run_periodic(self, interval):
        while not self._stop_event.wait(interval):
            self.backup_database()

    def stop_periodic_backup(self):
        self._stop_event.set()

    def is_periodic_running(self):
        return self._thread is not None and self._thread.is_alive()


backup_service = BackupService()
