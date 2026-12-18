"""Database backup, restore and periodic automatic backups."""

import datetime
import glob
import os
import sqlite3
import threading

from config.settings import BACKUP_INTERVAL_HOURS, FILE_PATHS, ensure_directories
from utils.database import db_manager
from utils.logger import log_error, log_operation


class BackupService:

    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None

    @staticmethod
    def _copy_database(source_path, target_path):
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
        """Create library_backup_<timestamp>.db in data/backup. Returns the path or None."""
        try:
            ensure_directories()
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            path = os.path.join(FILE_PATHS["backup_dir"], f"library_backup_{stamp}.db")
            self._copy_database(db_manager.db_path, path)
            log_operation("BACKUP_CREATE", "system", f"backup created: {path}")
            return path
        except (OSError, sqlite3.Error) as exc:
            log_error("create_backup", str(exc))
            return None

    def list_backups(self):
        try:
            pattern = os.path.join(FILE_PATHS["backup_dir"], "library_backup_*.db")
            return sorted(glob.glob(pattern))
        except OSError as exc:
            log_error("list_backups", str(exc))
            return []

    def restore_backup(self, backup_path):
        """Restore the live database from a backup file. A safety backup is taken first."""
        path = (backup_path or "").strip().strip('"')
        if not path or not os.path.isfile(path):
            log_error("restore_backup", f"backup file not found: {path}")
            return False
        try:
            self.create_backup()
            db_manager.close_all()
            self._copy_database(path, db_manager.db_path)
            db_manager.close_all()
            log_operation("BACKUP_RESTORE", "system", f"database restored from {path}")
            return True
        except (OSError, sqlite3.Error) as exc:
            log_error("restore_backup", str(exc))
            return False

    def start_periodic_backup(self, interval_hours=BACKUP_INTERVAL_HOURS):
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()

        def _loop():
            while not self._stop_event.wait(interval_hours * 3600):
                self.create_backup()

        self._thread = threading.Thread(target=_loop, name="periodic-backup", daemon=True)
        self._thread.start()

    def stop_periodic_backup(self):
        self._stop_event.set()


backup_service = BackupService()
