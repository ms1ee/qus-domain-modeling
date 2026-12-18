"""Database backup, restore and periodic automatic backup."""
import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_INTERVAL_HOURS, DB_TIMEOUT_SECONDS, FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_operation, log_system_event


class BackupManager:
    def __init__(self, backup_dir=None):
        self.backup_dir = backup_dir or FILE_PATHS["backup_dir"]
        self._thread = None
        self._stop = threading.Event()

    def backup_database(self):
        """Create a library_backup_*.db snapshot. Returns the file path or None."""
        try:
            os.makedirs(self.backup_dir, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            destination = os.path.join(self.backup_dir, f"library_backup_{stamp}.db")
            source = sqlite3.connect(db_manager.db_path, timeout=DB_TIMEOUT_SECONDS)
            target = sqlite3.connect(destination)
            try:
                source.backup(target)
            finally:
                target.close()
                source.close()
            log_operation("BACKUP", "system", f"backup created: {destination}")
            return destination
        except (sqlite3.Error, OSError) as exc:
            log_error("BACKUP", str(exc))
            return None

    def restore_database(self, backup_path):
        """Restore the live database from a backup file. Returns True on success."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("RESTORE", f"backup file not found: {backup_path}")
            return False
        try:
            check = sqlite3.connect(backup_path)
            try:
                result = check.execute("PRAGMA quick_check").fetchone()
            finally:
                check.close()
            if not result or result[0] != "ok":
                log_error("RESTORE", f"backup failed integrity check: {backup_path}")
                return False
            self.backup_database()  # Safety copy of the current data before overwriting.
            db_manager.close_all()
            source = sqlite3.connect(backup_path)
            target = sqlite3.connect(db_manager.db_path)
            try:
                source.backup(target)
            finally:
                target.close()
                source.close()
            log_system_event("RESTORE", f"database restored from {backup_path}")
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("RESTORE", str(exc))
            return False

    def list_backups(self):
        pattern = os.path.join(self.backup_dir, "library_backup_*.db")
        return sorted(glob.glob(pattern))

    def start_periodic_backup(self, interval_hours=BACKUP_INTERVAL_HOURS):
        """Start a daemon thread that backs up the database periodically."""
        if self._thread is not None and self._thread.is_alive():
            return False
        seconds = max(1.0, float(interval_hours) * 3600)
        self._stop.clear()

        def _loop():
            while not self._stop.wait(seconds):
                self.backup_database()

        self._thread = threading.Thread(target=_loop, name="periodic-backup", daemon=True)
        self._thread.start()
        log_system_event("BACKUP_SCHEDULE", f"periodic backup every {interval_hours} hour(s)")
        return True

    def stop_periodic_backup(self):
        self._stop.set()


backup_manager = BackupManager()
