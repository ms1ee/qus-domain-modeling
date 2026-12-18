"""Database backup, restore and periodic automatic backup."""
import datetime
import glob
import os
import sqlite3
import threading

from config.settings import BACKUP_INTERVAL_SECONDS, FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_operation, log_system_event


class BackupManager:
    """Creates and restores SQLite backups in data/backup."""

    def __init__(self):
        self.interval = BACKUP_INTERVAL_SECONDS
        self._stop_event = threading.Event()
        self._thread = None

    @staticmethod
    def _copy_database(source, target):
        src = sqlite3.connect(source)
        dst = sqlite3.connect(target)
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()

    def backup_database(self):
        """Create a timestamped backup file. Returns its path, or None on failure."""
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            target = os.path.join(FILE_PATHS["backup_dir"], f"library_backup_{stamp}.db")
            self._copy_database(db_manager.db_path, target)
            log_system_event("backup_created", target)
            return target
        except (OSError, sqlite3.Error) as exc:
            log_error("backup", str(exc))
            return None

    def list_backups(self):
        """Return the sorted list of backup file paths."""
        return sorted(glob.glob(os.path.join(FILE_PATHS["backup_dir"], "library_backup_*.db")))

    def restore_database(self, backup_path):
        """Restore the live database from a backup file. A safety backup is taken first."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("restore", f"backup not found: {backup_path}")
            return False
        try:
            check = sqlite3.connect(backup_path)
            try:
                result = check.execute("PRAGMA integrity_check").fetchone()
            finally:
                check.close()
            if not result or result[0] != "ok":
                log_error("restore", "backup failed integrity check")
                return False
        except sqlite3.Error as exc:
            log_error("restore", f"invalid backup file: {exc}")
            return False

        self.backup_database()  # safety copy of the current data
        try:
            self._copy_database(backup_path, db_manager.db_path)
            log_operation("restore_database", "system", f"restored from {os.path.basename(backup_path)}")
            return True
        except (OSError, sqlite3.Error) as exc:
            log_error("restore", str(exc))
            return False

    def _run_periodic(self):
        while not self._stop_event.wait(self.interval):
            self.backup_database()

    def start_periodic_backup(self, interval=None):
        """Start a background daemon thread that creates backups at a fixed interval."""
        if interval:
            self.interval = interval
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_periodic, name="periodic-backup", daemon=True)
        self._thread.start()
        log_system_event("periodic_backup", f"started, interval={self.interval}s")

    def stop_periodic_backup(self):
        """Stop the periodic backup thread."""
        self._stop_event.set()


backup_manager = BackupManager()
