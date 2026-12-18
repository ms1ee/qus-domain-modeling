"""Database backup, restore and periodic automatic backups."""
import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_system_event

SQLITE_HEADER = b"SQLite format 3\x00"


class BackupService:
    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None
        self.last_backup_path = None

    @staticmethod
    def _copy_database(source_path, target_path):
        """Copy a SQLite database using the online backup API (src.backup(dst))."""
        source = sqlite3.connect(source_path)
        try:
            target = sqlite3.connect(target_path)
            try:
                source.backup(target)
            finally:
                target.close()
        finally:
            source.close()

    @staticmethod
    def _is_sqlite_file(path):
        try:
            with open(path, "rb") as handle:
                return handle.read(16) == SQLITE_HEADER
        except OSError:
            return False

    def backup_database(self):
        """Create library_backup_<timestamp>.db in data/backup. Returns (success, path_or_message)."""
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            target = os.path.join(FILE_PATHS["backup_dir"], f"library_backup_{stamp}.db")
            self._copy_database(db_manager.db_path, target)
            self.last_backup_path = target
            log_system_event("BACKUP", f"database backed up to {target}")
            return True, target
        except (OSError, sqlite3.Error) as exc:
            log_error("backup", repr(exc))
            return False, "Backup failed. Check disk space and folder permissions."

    def restore_database(self, backup_path):
        """Replace the current database with a backup file. Returns (success, message)."""
        path = (backup_path or "").strip().strip('"')
        if not path or not os.path.isfile(path):
            return False, "Backup file not found."
        if not self._is_sqlite_file(path):
            return False, "The selected file is not a valid SQLite database backup."
        ok, safety = self.backup_database()
        if not ok:
            return False, "Could not create a safety copy before restoring; restore cancelled."
        try:
            self._copy_database(path, db_manager.db_path)
        except (OSError, sqlite3.Error) as exc:
            log_error("restore", repr(exc))
            return False, "Restore failed. The current database may be unchanged."
        log_system_event("RESTORE", f"database restored from {path}")
        return True, (f"Database restored from {path}. A safety copy of the previous data was "
                      f"saved to {safety}.")

    def list_backups(self):
        pattern = os.path.join(FILE_PATHS["backup_dir"], "library_backup_*.db")
        return sorted(glob.glob(pattern))

    def start_auto_backup(self, interval_hours):
        """Start a daemon thread that backs up the database periodically."""
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        interval = max(1.0, float(interval_hours)) * 3600.0

        def _loop():
            while not self._stop_event.wait(interval):
                self.backup_database()

        self._thread = threading.Thread(target=_loop, name="auto-backup", daemon=True)
        self._thread.start()

    def stop_auto_backup(self):
        self._stop_event.set()


backup_service = BackupService()
