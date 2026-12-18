"""Data backup, recovery and periodic automatic backups."""
import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_INTERVAL_HOURS, FILE_PATHS, ensure_directories
from services.context import current_actor
from utils.database import db_manager, init_database
from utils.logger import log_error, log_operation

_REQUIRED_TABLES = {"user", "book", "user_book"}


class BackupService:
    """Creates and restores database backups under data/backup."""

    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None

    def create_backup(self):
        """Save a backup file. Returns its path, or None on failure."""
        ensure_directories()
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = os.path.join(FILE_PATHS["backup_dir"], f"library_backup_{stamp}.db")
        if db_manager.backup_to_file(path):
            log_operation("BACKUP", current_actor(), f"Backup created: {path}")
            return path
        return None

    def list_backups(self):
        pattern = os.path.join(FILE_PATHS["backup_dir"], "library_backup_*.db")
        return sorted(glob.glob(pattern))

    def restore_backup(self, backup_path):
        path = str(backup_path or "").strip()
        if not path or not os.path.isfile(path):
            return False, "Backup file not found."
        try:
            conn = sqlite3.connect(path)
            try:
                tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            finally:
                conn.close()
        except (sqlite3.Error, OSError) as exc:
            log_error("restore_backup", str(exc))
            return False, "The selected file is not a valid backup database."
        if not _REQUIRED_TABLES.issubset(tables):
            return False, "The backup does not contain the required library tables."
        if not db_manager.restore_from_file(path):
            return False, "Restore failed. See the system log for details."
        init_database()
        log_operation("RESTORE", current_actor(), f"Database restored from {path}")
        return True, f"Database restored from '{os.path.basename(path)}'."

    def start_periodic_backup(self, interval_hours=BACKUP_INTERVAL_HOURS):
        """Start a daemon thread that creates a backup every interval_hours."""
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()

        def _loop():
            while not self._stop_event.wait(interval_hours * 3600):
                try:
                    self.create_backup()
                except Exception as exc:  # keep the scheduler alive
                    log_error("periodic_backup", repr(exc))

        self._thread = threading.Thread(target=_loop, name="periodic-backup", daemon=True)
        self._thread.start()

    def stop_periodic_backup(self):
        self._stop_event.set()


backup_service = BackupService()
