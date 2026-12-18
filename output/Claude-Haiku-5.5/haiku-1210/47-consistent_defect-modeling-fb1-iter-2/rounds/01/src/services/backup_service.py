"""Data backup, recovery and periodic automatic backup."""
import datetime
import glob
import os
import sqlite3
import threading

from config.settings import BACKUP_INTERVAL_HOURS, FILE_PATHS, ensure_directories
from utils.database import db_manager
from utils.logger import log_error, log_operation, log_system_event


class BackupService:
    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None

    def backup_database(self):
        """Create a timestamped copy of the database. Returns the path or None."""
        try:
            ensure_directories()
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            path = os.path.join(FILE_PATHS["backup_dir"], f"library_backup_{stamp}.db")
            source = sqlite3.connect(db_manager.db_path, timeout=10)
            try:
                target = sqlite3.connect(path)
                try:
                    source.backup(target)
                finally:
                    target.close()
            finally:
                source.close()
        except (sqlite3.Error, OSError) as exc:
            log_error("backup_database", str(exc))
            return None
        log_operation("backup", "system", f"Backup created: {path}")
        return path

    def list_backups(self):
        pattern = os.path.join(FILE_PATHS["backup_dir"], "library_backup_*.db")
        return sorted(glob.glob(pattern))

    def restore_database(self, backup_path):
        """Restore the database from a backup file. Returns (bool, message)."""
        if not backup_path or not os.path.isfile(backup_path):
            return False, "Backup file not found."
        try:
            check = sqlite3.connect(backup_path)
            try:
                names = {row[0] for row in check.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()}
            finally:
                check.close()
            if not {"user", "book", "user_book"} <= names:
                return False, "The selected file is not a valid library backup."

            safety = self.backup_database()
            db_manager.close_all()
            source = sqlite3.connect(backup_path)
            try:
                target = sqlite3.connect(db_manager.db_path)
                try:
                    source.backup(target)
                finally:
                    target.close()
            finally:
                source.close()
            db_manager.create_tables()
        except (sqlite3.Error, OSError) as exc:
            log_error("restore_database", str(exc))
            return False, "Restore failed. The database was not changed by the backup."

        log_operation("restore", "admin", f"Restored from {backup_path}")
        note = f" Safety copy saved to {safety}." if safety else ""
        return True, f"Database restored from {backup_path}.{note}"

    def start_periodic_backup(self, interval_hours=BACKUP_INTERVAL_HOURS):
        """Start a daemon thread that backs up the database periodically."""
        if self._thread is not None and self._thread.is_alive():
            return self._thread
        self._stop_event.clear()
        interval_seconds = max(1, int(interval_hours * 3600))

        def _loop():
            while not self._stop_event.wait(interval_seconds):
                self.backup_database()

        self._thread = threading.Thread(target=_loop, name="periodic-backup", daemon=True)
        self._thread.start()
        log_system_event("periodic_backup", f"started, interval {interval_hours} hour(s)")
        return self._thread

    def stop_periodic_backup(self):
        self._stop_event.set()

    def periodic_backup_running(self):
        return self._thread is not None and self._thread.is_alive()


backup_service = BackupService()
