"""Database backup, restore and periodic automatic backups."""
import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_INTERVAL_HOURS, FILE_PATHS
from utils.database import DatabaseError, db_manager
from utils.logger import current_actor, log_error, log_operation, log_system_event

BACKUP_PREFIX = "library_backup_"
BACKUP_SUFFIX = ".db"


class BackupService:
    """Creates, lists and restores SQLite backups in data/backup."""

    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None
        self._lock = threading.Lock()

    @staticmethod
    def _backup_dir():
        directory = FILE_PATHS["backup_dir"]
        os.makedirs(directory, exist_ok=True)
        return directory

    @staticmethod
    def _copy_database(source_path, target_path):
        source = sqlite3.connect(source_path)
        try:
            target = sqlite3.connect(target_path)
            try:
                source.backup(target)
            finally:
                target.close()
        finally:
            source.close()

    @staticmethod
    def _is_valid_backup(path):
        try:
            conn = sqlite3.connect(path)
            try:
                row = conn.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'user'"
                ).fetchone()
                return row is not None
            finally:
                conn.close()
        except sqlite3.Error:
            return False

    def backup_database(self):
        """Create a timestamped backup. Returns the backup path or None."""
        try:
            if not os.path.isfile(db_manager.db_path):
                log_error("BACKUP", "database file does not exist")
                return None
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            target = os.path.join(self._backup_dir(), f"{BACKUP_PREFIX}{stamp}{BACKUP_SUFFIX}")
            self._copy_database(db_manager.db_path, target)
        except (OSError, sqlite3.Error) as exc:
            log_error("BACKUP", str(exc))
            return None
        log_operation("BACKUP", current_actor(), f"created {target}")
        return target

    def list_backups(self):
        """Return backup file paths, oldest first."""
        try:
            pattern = os.path.join(self._backup_dir(), f"{BACKUP_PREFIX}*{BACKUP_SUFFIX}")
            return sorted(glob.glob(pattern))
        except OSError as exc:
            log_error("BACKUP_LIST", str(exc))
            return []

    def restore_database(self, backup_path):
        """Restore the database from a backup file. Returns (success, message)."""
        if not backup_path or not os.path.isfile(backup_path):
            return False, "Backup file not found."
        if not self._is_valid_backup(backup_path):
            return False, "The selected file is not a valid library database backup."
        safety = self.backup_database()
        try:
            db_manager.close_all()
            self._copy_database(backup_path, db_manager.db_path)
            db_manager.ensure_schema()
        except (OSError, sqlite3.Error, DatabaseError) as exc:
            log_error("RESTORE", str(exc))
            return False, "Restore failed. Check file permissions and the system log."
        log_operation("RESTORE", current_actor(), f"restored from {backup_path}")
        return True, (f"Database restored from {os.path.basename(backup_path)}. "
                      f"Safety backup: {safety or 'not created'}.")

    def start_periodic_backup(self, interval_hours=BACKUP_INTERVAL_HOURS):
        """Start a daemon thread that backs up the database periodically."""
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return False
            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._periodic_loop,
                args=(interval_hours * 3600,),
                name="periodic-backup",
                daemon=True,
            )
            self._thread.start()
        log_system_event("BACKUP_SCHEDULER", f"automatic backup every {interval_hours} hour(s)")
        return True

    def _periodic_loop(self, interval_seconds):
        while not self._stop_event.wait(interval_seconds):
            self.backup_database()

    def stop_periodic_backup(self):
        self._stop_event.set()


backup_service = BackupService()
