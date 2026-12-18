"""Database backup, recovery and periodic automatic backups."""

import datetime
import glob
import os
import sqlite3
import threading

from config.settings import BUSINESS_RULES, FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_operation, log_system_event

SQLITE_HEADER = b"SQLite format 3\x00"
BACKUP_PREFIX = "library_backup_"


class BackupService:
    """Creates and restores SQLite snapshots in the data/backup directory."""

    def __init__(self, backup_dir=None):
        self.backup_dir = backup_dir or FILE_PATHS["backup_dir"]
        self.interval_seconds = BUSINESS_RULES["auto_backup_interval_seconds"]
        self._stop_event = threading.Event()
        self._thread = None

    @staticmethod
    def _copy_database(source_path, target_path):
        source = sqlite3.connect(source_path, timeout=10)
        try:
            target = sqlite3.connect(target_path)
            try:
                source.backup(target)
            finally:
                target.close()
        finally:
            source.close()

    def create_backup(self):
        """Create a timestamped backup. Returns the backup path or None."""
        try:
            os.makedirs(self.backup_dir, exist_ok=True)
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            path = os.path.join(self.backup_dir, f"{BACKUP_PREFIX}{stamp}.db")
            with db_manager.write_lock:
                self._copy_database(db_manager.db_path, path)
            log_operation("backup", "system", f"backup created: {path}")
            return path
        except (OSError, sqlite3.Error) as exc:
            log_error("backup", str(exc))
            return None

    def list_backups(self) -> list:
        """Backup files, newest first."""
        pattern = os.path.join(self.backup_dir, f"{BACKUP_PREFIX}*.db")
        return sorted(glob.glob(pattern), reverse=True)

    def restore_backup(self, backup_path) -> bool:
        """Restore the database from a backup file. A safety backup is made first."""
        try:
            if not os.path.isfile(backup_path):
                log_error("restore", f"backup not found: {backup_path}")
                return False
            with open(backup_path, "rb") as handle:
                header = handle.read(16)
            if header != SQLITE_HEADER:
                log_error("restore", f"not a valid SQLite backup: {backup_path}")
                return False
            if self.create_backup() is None:
                log_error("restore", "safety backup failed; restore aborted")
                return False
            with db_manager.write_lock:
                self._copy_database(backup_path, db_manager.db_path)
            log_operation("restore", "system", f"database restored from {backup_path}")
            return True
        except (OSError, sqlite3.Error) as exc:
            log_error("restore", str(exc))
            return False

    def start_auto_backup(self, interval_seconds=None) -> bool:
        """Start the periodic automatic backup thread (daemon)."""
        if self.is_auto_backup_running():
            return True
        interval = interval_seconds or self.interval_seconds
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._auto_loop, args=(interval,),
                                        name="auto-backup", daemon=True)
        self._thread.start()
        log_system_event("auto_backup", f"started with interval {interval} seconds")
        return True

    def _auto_loop(self, interval):
        while not self._stop_event.wait(interval):
            self.create_backup()

    def stop_auto_backup(self):
        self._stop_event.set()

    def is_auto_backup_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()


backup_service = BackupService()
