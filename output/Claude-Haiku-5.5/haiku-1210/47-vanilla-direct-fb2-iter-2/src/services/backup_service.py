"""Database backup, recovery and periodic automatic backup."""
import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_INTERVAL_HOURS, FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_system_event

BACKUP_PATTERN = "library_backup_*.db"
REQUIRED_TABLES = {"user", "book", "user_book"}


class BackupService:
    """Creates, lists and restores database backups in data/backup."""

    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None

    @staticmethod
    def _copy_database(source, destination):
        src = sqlite3.connect(source)
        try:
            dst = sqlite3.connect(destination)
            try:
                src.backup(dst)
            finally:
                dst.close()
        finally:
            src.close()

    @staticmethod
    def _is_valid_backup(path) -> bool:
        try:
            conn = sqlite3.connect(path)
            try:
                names = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            finally:
                conn.close()
            return REQUIRED_TABLES.issubset(names)
        except sqlite3.Error:
            return False

    def backup_database(self):
        """Create library_backup_<timestamp>.db in data/backup. Returns the path or None."""
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            path = os.path.join(FILE_PATHS["backup_dir"], f"library_backup_{stamp}.db")
            self._copy_database(db_manager.db_path, path)
            log_system_event("BACKUP", f"backup created: {path}")
            return path
        except (OSError, sqlite3.Error) as exc:
            log_error("BACKUP", str(exc))
            return None

    def restore_database(self, backup_path):
        """Restore the database from a backup file. Returns (bool, message)."""
        if not backup_path or not os.path.isfile(backup_path):
            return False, "Backup file not found."
        if not self._is_valid_backup(backup_path):
            return False, "The selected file is not a valid library backup."
        safety_copy = self.backup_database()
        try:
            self._copy_database(backup_path, db_manager.db_path)
        except PermissionError:
            log_error("RESTORE", "permission denied")
            return False, "Permission denied while restoring the database."
        except (OSError, sqlite3.Error) as exc:
            log_error("RESTORE", str(exc))
            return False, "Restore failed. The database may be busy; please try again."
        log_system_event("RESTORE", f"database restored from {backup_path}")
        note = f" A safety copy of the previous data was saved to {safety_copy}." if safety_copy else ""
        return True, "Database restored successfully." + note

    @staticmethod
    def list_backups() -> list:
        return sorted(glob.glob(os.path.join(FILE_PATHS["backup_dir"], BACKUP_PATTERN)))

    def latest_backup(self):
        backups = self.list_backups()
        return backups[-1] if backups else None

    def start_periodic_backup(self, interval_hours=BACKUP_INTERVAL_HOURS) -> bool:
        """Start a daemon thread that backs up the database periodically."""
        if self._thread is not None and self._thread.is_alive():
            return False
        self._stop_event.clear()
        interval = max(60.0, float(interval_hours) * 3600)

        def _loop():
            while not self._stop_event.wait(interval):
                self.backup_database()

        self._thread = threading.Thread(target=_loop, name="auto-backup", daemon=True)
        self._thread.start()
        log_system_event("AUTO_BACKUP", f"scheduled every {interval_hours} hour(s)")
        return True

    def stop_periodic_backup(self):
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=2)


backup_service = BackupService()
