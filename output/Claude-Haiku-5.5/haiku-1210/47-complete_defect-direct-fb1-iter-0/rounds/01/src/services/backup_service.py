"""Data backup and recovery for the SQLite database (files stored in data/backup)."""
import fnmatch
import glob
import os
import sqlite3
import threading
import time
from datetime import datetime

from config.settings import BACKUP_INTERVAL_SECONDS, FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_operation, log_system_event

BACKUP_PATTERN = "library_backup_*.db"
REQUIRED_TABLES = {"user", "book", "user_book"}


class BackupService:
    """Creates, lists and restores backups; can run a periodic backup thread."""

    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None

    def _backup_dir(self):
        os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
        return FILE_PATHS["backup_dir"]

    def create_backup(self):
        """Create a consistent copy of the database. Returns the backup path or None."""
        try:
            name = f"library_backup_{datetime.now():%Y%m%d_%H%M%S_%f}.db"
            path = os.path.join(self._backup_dir(), name)
            with db_manager.write_lock:
                source = sqlite3.connect(db_manager.db_path, timeout=10)
                target = sqlite3.connect(path)
                try:
                    source.backup(target)
                finally:
                    target.close()
                    source.close()
            log_operation("BACKUP", "system", f"Backup created: {path}")
            return path
        except (sqlite3.Error, OSError) as exc:
            log_error("backup", str(exc))
            return None

    def list_backups(self):
        """Return backup file paths, newest first."""
        try:
            return sorted(glob.glob(os.path.join(FILE_PATHS["backup_dir"], BACKUP_PATTERN)), reverse=True)
        except OSError as exc:
            log_error("list_backups", str(exc))
            return []

    def restore_backup(self, backup_path):
        """Restore the database from a backup file. A safety backup is created first."""
        if not backup_path or not os.path.isfile(backup_path):
            return False, "Backup file not found."
        file_name = os.path.basename(backup_path)
        if not fnmatch.fnmatch(file_name, BACKUP_PATTERN):
            return False, "Invalid backup file name."
        try:
            check = sqlite3.connect(backup_path)
            try:
                tables = {row[0] for row in check.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            finally:
                check.close()
        except sqlite3.Error:
            return False, "The selected file is not a valid database backup."
        missing = REQUIRED_TABLES - tables
        if missing:
            return False, f"The backup is missing table(s): {', '.join(sorted(missing))}."
        safety = self.create_backup()
        if safety is None:
            return False, "Could not create a safety backup; restore aborted."
        try:
            with db_manager.write_lock:
                source = sqlite3.connect(backup_path, timeout=10)
                target = sqlite3.connect(db_manager.db_path, timeout=10)
                try:
                    source.backup(target)
                finally:
                    target.close()
                    source.close()
        except (sqlite3.Error, OSError) as exc:
            log_error("restore", str(exc))
            return False, f"Restore failed: {exc}"
        log_operation("RESTORE", "system", f"Database restored from {file_name}")
        return True, (f"Database restored from {file_name}. "
                      f"A safety backup was saved as {os.path.basename(safety)}.")

    def start_periodic_backup(self, interval=BACKUP_INTERVAL_SECONDS):
        """Create a backup if the latest one is older than `interval`, then back up periodically."""
        if self._thread is not None and self._thread.is_alive():
            return
        needs_backup = True
        backups = self.list_backups()
        if backups:
            try:
                needs_backup = (time.time() - os.path.getmtime(backups[0])) >= interval
            except OSError:
                needs_backup = True
        if needs_backup:
            self.create_backup()
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._loop, args=(interval,), daemon=True, name="periodic-backup")
        self._thread.start()
        log_system_event("BACKUP", f"Periodic backup scheduled every {interval} seconds")

    def _loop(self, interval):
        while not self._stop_event.wait(interval):
            self.create_backup()

    def stop_periodic_backup(self):
        self._stop_event.set()


backup_service = BackupService()
