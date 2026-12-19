"""Database backup, restore and periodic automatic backup."""
import datetime
import glob
import os
import sqlite3
import threading

from config.settings import BACKUP_INTERVAL_SECONDS, FILE_PATHS
from utils.database import db_manager, ensure_schema
from utils.logger import log_error, log_system_event

MAX_BACKUPS = 10
BACKUP_ERRORS = (sqlite3.Error, OSError)


class BackupManager:
    """Creates, lists, restores and schedules database backups."""

    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None
        self._lock = threading.Lock()

    def _copy_database(self, source_path, target_path):
        source = sqlite3.connect(source_path)
        target = sqlite3.connect(target_path)
        try:
            source.backup(target)
        finally:
            target.close()
            source.close()

    def backup_database(self):
        """Create library_backup_*.db in data/backup. Returns the path or None."""
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            target = os.path.join(FILE_PATHS["backup_dir"], f"library_backup_{stamp}.db")
            self._copy_database(db_manager.db_path, target)
            self._prune_old_backups()
            log_system_event("backup", f"backup created: {target}")
            return target
        except BACKUP_ERRORS as exc:
            log_error("backup", str(exc))
            return None

    def list_backups(self):
        """Return the sorted list of backup file paths."""
        try:
            pattern = os.path.join(FILE_PATHS["backup_dir"], "library_backup_*.db")
            return sorted(glob.glob(pattern))
        except OSError as exc:
            log_error("backup_list", str(exc))
            return []

    def _prune_old_backups(self):
        backups = self.list_backups()
        for old in backups[:-MAX_BACKUPS] if len(backups) > MAX_BACKUPS else []:
            try:
                os.remove(old)
            except OSError as exc:
                log_error("backup_prune", str(exc))

    def restore_database(self, backup_path):
        """Restore the live database from a backup file. A safety copy is taken first."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("restore", f"backup file not found: {backup_path}")
            return False
        try:
            self.backup_database()
            db_manager.close_all()
            self._copy_database(backup_path, db_manager.db_path)
            ensure_schema()
            log_system_event("restore", f"database restored from {backup_path}")
            return True
        except BACKUP_ERRORS as exc:
            log_error("restore", str(exc))
            return False

    def start_auto_backup(self, interval_seconds=BACKUP_INTERVAL_SECONDS):
        """Start a daemon thread that backs up the database periodically."""
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return False
            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._auto_loop, args=(interval_seconds,), name="auto-backup", daemon=True
            )
            self._thread.start()
            log_system_event("auto_backup", f"automatic backup every {interval_seconds} seconds")
            return True

    def _auto_loop(self, interval_seconds):
        while not self._stop_event.wait(interval_seconds):
            self.backup_database()

    def stop_auto_backup(self):
        self._stop_event.set()


backup_manager = BackupManager()
