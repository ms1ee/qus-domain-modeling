"""Database backup, restore and periodic automatic backups."""
import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_INTERVAL_HOURS, FILE_PATHS
from utils.database import db_manager, init_database
from utils.logger import log_error, log_operation, log_system_event

BACKUP_PREFIX = "library_backup_"


class BackupService:
    """Creates and restores SQLite backups under data/backup."""

    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None

    def _backup_dir(self):
        os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
        return FILE_PATHS["backup_dir"]

    def backup_database(self):
        """Copy the live database into data/backup. Returns the file path or None."""
        try:
            dest = os.path.join(
                self._backup_dir(), f"{BACKUP_PREFIX}{datetime.now():%Y%m%d_%H%M%S}.db"
            )
            source = sqlite3.connect(db_manager.db_path, timeout=10)
            target = sqlite3.connect(dest)
            try:
                source.backup(target)
            finally:
                target.close()
                source.close()
            log_operation("backup", "system", dest)
            return dest
        except (OSError, sqlite3.Error) as exc:
            log_error("backup", str(exc))
            return None

    def list_backups(self):
        pattern = os.path.join(FILE_PATHS["backup_dir"], f"{BACKUP_PREFIX}*.db")
        try:
            return sorted(glob.glob(pattern))
        except OSError:
            return []

    def restore_database(self, backup_path):
        """Replace the current database with a backup. Returns True on success."""
        if not backup_path or not os.path.isfile(str(backup_path).strip()):
            log_error("restore", f"backup file not found: {backup_path}")
            return False
        path = str(backup_path).strip()
        try:
            check = sqlite3.connect(path, timeout=10)
            try:
                tables = check.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name='user'"
                ).fetchall()
            finally:
                check.close()
            if not tables:
                log_error("restore", f"{path} is not a library backup")
                return False

            self.backup_database()  # safety copy of the current data
            source = sqlite3.connect(path, timeout=10)
            target = sqlite3.connect(db_manager.db_path, timeout=10)
            try:
                source.backup(target)
            finally:
                target.close()
                source.close()
            init_database()
            log_operation("restore", "admin", path)
            return True
        except (OSError, sqlite3.Error) as exc:
            log_error("restore", str(exc))
            return False

    def start_periodic_backup(self, interval_hours=BACKUP_INTERVAL_HOURS):
        if self._thread is not None and self._thread.is_alive():
            return
        seconds = max(1.0, float(interval_hours) * 3600)
        self._stop_event.clear()

        def loop():
            while not self._stop_event.wait(seconds):
                self.backup_database()

        self._thread = threading.Thread(target=loop, name="periodic-backup", daemon=True)
        self._thread.start()
        log_system_event("periodic_backup", f"scheduled every {interval_hours} hour(s)")

    def stop_periodic_backup(self):
        self._stop_event.set()


backup_service = BackupService()
