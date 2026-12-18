"""Data backup and recovery service with optional periodic automatic backups."""
import datetime
import glob
import os
import sqlite3
import threading

from config.settings import AUTO_BACKUP_INTERVAL_SECONDS, FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_operation, log_system_event

BACKUP_PATTERN = "library_backup_*.db"


def _copy_database(src_path, dst_path):
    """Copy an SQLite database using the online backup API."""
    if not os.path.isfile(src_path):
        raise FileNotFoundError(f"Database file not found: {src_path}")
    src = sqlite3.connect(src_path)
    try:
        dst = sqlite3.connect(dst_path)
        try:
            src.backup(dst)
        finally:
            dst.close()
    finally:
        src.close()


class BackupService:
    """Creates, lists and restores database backups stored in data/backup."""

    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None

    def create_backup(self):
        """Create a timestamped backup. Returns the backup path or None."""
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            path = os.path.join(FILE_PATHS["backup_dir"], f"library_backup_{stamp}.db")
            counter = 1
            while os.path.exists(path):
                path = os.path.join(FILE_PATHS["backup_dir"], f"library_backup_{stamp}_{counter}.db")
                counter += 1
            _copy_database(db_manager.db_path, path)
            log_operation("backup_created", "system", path)
            return path
        except (OSError, sqlite3.Error) as exc:
            log_error("create_backup", str(exc))
            return None

    def list_backups(self):
        """Return the full paths of all backup files, oldest first."""
        pattern = os.path.join(FILE_PATHS["backup_dir"], BACKUP_PATTERN)
        try:
            return sorted(glob.glob(pattern))
        except OSError as exc:
            log_error("list_backups", str(exc))
            return []

    def restore_backup(self, backup_path):
        """Restore the database from a backup file. Returns True on success, False otherwise."""
        try:
            path = backup_path
            if not os.path.isabs(path):
                path = os.path.join(FILE_PATHS["backup_dir"], path)
            if not os.path.isfile(path):
                raise FileNotFoundError(f"Backup file not found: {path}")
            check = sqlite3.connect(path)
            try:
                integrity = check.execute("PRAGMA quick_check").fetchone()
                has_user = check.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name='user'").fetchone()
            finally:
                check.close()
            if not integrity or integrity[0] != "ok" or not has_user:
                log_error("restore_backup", f"invalid backup file: {path}")
                return False
            self.create_backup()  # safety copy of the current data before overwriting
            db_manager.close_all()
            _copy_database(path, db_manager.db_path)
            db_manager.close_all()
            log_operation("restore_backup", "system", f"from={path}")
            return True
        except (OSError, sqlite3.Error) as exc:
            log_error("restore_backup", str(exc))
            return False

    def start_auto_backup(self, interval_seconds=AUTO_BACKUP_INTERVAL_SECONDS):
        """Start a daemon thread that creates a backup every interval_seconds."""
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()

        def _loop():
            while not self._stop_event.wait(interval_seconds):
                self.create_backup()

        self._thread = threading.Thread(target=_loop, name="auto-backup", daemon=True)
        self._thread.start()
        log_system_event("auto_backup_started", f"interval={interval_seconds}s")

    def stop_auto_backup(self):
        self._stop_event.set()


backup_service = BackupService()
