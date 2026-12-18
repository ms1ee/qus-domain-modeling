"""Data backup and recovery for the SQLite database (data/backup)."""

import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_INTERVAL_HOURS, FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_operation, log_system_event

SQLITE_HEADER = b"SQLite format 3\x00"


class BackupManager:
    """Creates, lists and restores database backups and runs periodic backups."""

    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None
        self._guard = threading.Lock()

    @staticmethod
    def _backup_dir():
        os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
        return FILE_PATHS["backup_dir"]

    @staticmethod
    def _copy_database(source_path, target_path):
        source = sqlite3.connect(source_path, timeout=10)
        target = sqlite3.connect(target_path, timeout=10)
        try:
            source.backup(target)
        finally:
            target.close()
            source.close()

    def backup_database(self, user="system"):
        """Create a timestamped backup file. Returns its path, or None on failure."""
        try:
            name = f"library_backup_{datetime.now():%Y%m%d_%H%M%S}.db"
            target = os.path.join(self._backup_dir(), name)
            self._copy_database(db_manager.db_path, target)
            log_operation("backup", user, f"created {name}")
            return target
        except (OSError, sqlite3.Error) as exc:
            log_error("backup", str(exc))
            return None

    def list_backups(self):
        """Return the sorted list of backup file paths."""
        try:
            return sorted(glob.glob(os.path.join(FILE_PATHS["backup_dir"], "library_backup_*.db")))
        except OSError:
            return []

    def restore_database(self, backup_path, user="system"):
        """Restore the database from a backup file. Returns True on success."""
        if not backup_path or not os.path.isfile(backup_path):
            print("Backup file not found.")
            return False
        try:
            with open(backup_path, "rb") as handle:
                header = handle.read(16)
            if header != SQLITE_HEADER:
                print("The selected file is not a valid SQLite backup.")
                log_error("restore", f"invalid backup file: {backup_path}")
                return False
            safety = self.backup_database(user)
            if safety:
                print(f"Current database saved as safety backup: {os.path.basename(safety)}")
            db_manager.close_all()
            self._copy_database(backup_path, db_manager.db_path)
            db_manager.init_schema()
            log_operation("restore", user, f"restored from {backup_path}")
            return True
        except (OSError, sqlite3.Error) as exc:
            log_error("restore", str(exc))
            return False

    def is_running(self):
        return self._thread is not None and self._thread.is_alive()

    def start_periodic_backup(self, interval_hours=BACKUP_INTERVAL_HOURS):
        """Start the background backup scheduler. Returns False if already running."""
        with self._guard:
            if self.is_running():
                return False
            self._stop_event.clear()
            interval = max(1.0, float(interval_hours) * 3600)
            self._thread = threading.Thread(
                target=self._loop, args=(interval,), daemon=True, name="periodic-backup"
            )
            self._thread.start()
        log_system_event("backup_scheduler", f"started, interval={interval_hours} hour(s)")
        return True

    def stop_periodic_backup(self):
        """Stop the background backup scheduler. Returns False if it was not running."""
        with self._guard:
            if not self.is_running():
                return False
            self._stop_event.set()
            self._thread = None
        log_system_event("backup_scheduler", "stopped")
        return True

    def _loop(self, interval):
        while not self._stop_event.wait(interval):
            self.backup_database("scheduler")


backup_manager = BackupManager()
