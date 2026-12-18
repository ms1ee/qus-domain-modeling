"""Database backup, restore and periodic automatic backups."""
import datetime
import glob
import os
import sqlite3
import threading

from config.settings import BUSINESS_RULES, FILE_PATHS
from utils.database import db_manager, init_database
from utils.logger import log_error, log_operation, log_system_event

BACKUP_PREFIX = "library_backup_"


def _copy_database(source, target):
    src_conn = sqlite3.connect(source)
    dst_conn = sqlite3.connect(target)
    try:
        src_conn.backup(dst_conn)
    finally:
        dst_conn.close()
        src_conn.close()


class BackupService:
    """Creates and restores SQLite backups saved in data/backup."""

    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None
        self._lock = threading.Lock()

    def backup_database(self):
        """Create a backup file and return its path, or None on failure."""
        try:
            if not os.path.exists(db_manager.db_path):
                log_error("backup_database", "database file does not exist")
                return None
            directory = FILE_PATHS["backup_dir"]
            os.makedirs(directory, exist_ok=True)
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            path = os.path.join(directory, f"{BACKUP_PREFIX}{stamp}.db")
            _copy_database(db_manager.db_path, path)
        except (sqlite3.Error, OSError) as exc:
            log_error("backup_database", str(exc))
            return None
        log_system_event("backup", f"backup created: {path}")
        return path

    def list_backups(self):
        pattern = os.path.join(FILE_PATHS["backup_dir"], f"{BACKUP_PREFIX}*.db")
        try:
            return sorted(glob.glob(pattern), reverse=True)
        except OSError as exc:
            log_error("list_backups", str(exc))
            return []

    def restore_database(self, backup_path):
        """Replace the current database with a backup file. Returns (bool, message)."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("restore_database", f"backup file not found: {backup_path}")
            return False, "Backup file not found."
        try:
            check = sqlite3.connect(backup_path)
            try:
                result = check.execute("PRAGMA integrity_check").fetchone()[0]
            finally:
                check.close()
            if result != "ok":
                return False, "The backup file is corrupted and cannot be restored."

            self.backup_database()  # safety copy of the current data
            db_manager.close()
            _copy_database(backup_path, db_manager.db_path)
            init_database()
        except sqlite3.Error:
            log_error("restore_database", "backup file is not a valid SQLite database")
            return False, "The selected file is not a valid database backup."
        except PermissionError:
            log_error("restore_database", "permission denied")
            return False, "Permission denied while restoring the database."
        except OSError as exc:
            log_error("restore_database", str(exc))
            return False, "Restore failed because of a file system error."
        log_operation("database_restore", None, f"restored from {os.path.basename(backup_path)}")
        return True, "Database restored from backup successfully."

    def start_auto_backup(self, interval_seconds=None):
        """Start a daemon thread that performs periodic backups."""
        interval = interval_seconds or BUSINESS_RULES["auto_backup_interval_seconds"]
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return self._thread
            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._auto_loop, args=(interval,), name="auto-backup", daemon=True)
            self._thread.start()
        return self._thread

    def _auto_loop(self, interval):
        while not self._stop_event.wait(interval):
            self.backup_database()

    def stop_auto_backup(self):
        self._stop_event.set()


backup_service = BackupService()
