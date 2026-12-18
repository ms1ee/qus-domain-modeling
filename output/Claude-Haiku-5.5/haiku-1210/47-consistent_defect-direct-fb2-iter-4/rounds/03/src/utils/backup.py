"""Database backup, restore and periodic automatic backup."""

import datetime
import glob
import os
import sqlite3
import threading

from config.settings import BACKUP_INTERVAL_SECONDS, FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_operation, log_system_event

BACKUP_PATTERN = "library_backup_*.db"


class BackupManager:
    def __init__(self, interval=BACKUP_INTERVAL_SECONDS):
        self.interval = interval
        self._stop_event = threading.Event()
        self._thread = None

    @staticmethod
    def _copy_database(source_path, target_path):
        """Copy a SQLite database using the online backup API."""
        if not os.path.isfile(source_path):
            raise FileNotFoundError(f"Source database not found: {source_path}")
        source = sqlite3.connect(source_path, timeout=10)
        target = None
        try:
            target = sqlite3.connect(target_path, timeout=10)
            source.backup(target)
        finally:
            if target is not None:
                target.close()
            source.close()

    def create_backup(self):
        """Create a timestamped backup in data/backup; return its path or None."""
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            path = os.path.join(FILE_PATHS["backup_dir"], f"library_backup_{stamp}.db")
            self._copy_database(db_manager.db_path, path)
            log_system_event("backup_created", path)
            return path
        except (sqlite3.Error, OSError) as exc:
            log_error("backup", str(exc))
            return None

    def list_backups(self):
        pattern = os.path.join(FILE_PATHS["backup_dir"], BACKUP_PATTERN)
        return sorted(glob.glob(pattern))

    def restore_backup(self, backup_path):
        """Restore the database from a backup file. Returns True on success."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("restore", f"backup file not found: {backup_path}")
            return False
        safety = None
        try:
            safety = self.create_backup()
            self._copy_database(backup_path, db_manager.db_path)
        except (sqlite3.Error, OSError) as exc:
            log_error("restore", str(exc))
            return False
        log_operation("restore_backup", "system", f"restored from {backup_path}; safety copy={safety}")
        return True

    def start_periodic_backup(self, interval=None):
        if self._thread is not None and self._thread.is_alive():
            return
        seconds = interval or self.interval
        self._stop_event.clear()

        def loop():
            while not self._stop_event.wait(seconds):
                self.create_backup()

        self._thread = threading.Thread(target=loop, name="periodic-backup", daemon=True)
        self._thread.start()
        log_system_event("auto_backup_started", f"interval={seconds}s")

    def stop_periodic_backup(self):
        self._stop_event.set()


backup_manager = BackupManager()
