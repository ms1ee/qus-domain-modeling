"""Data backup and recovery, including periodic automatic backups."""
import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import AUTO_BACKUP_INTERVAL_SECONDS, FILE_PATHS
from utils.database import DB_ERRORS, db_manager
from utils.logger import log_error, log_operation, log_system_event


class BackupService:
    """Creates, lists and restores database backups in data/backup."""

    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None
        self._lock = threading.Lock()

    def backup_database(self):
        """Create a backup file. Returns the backup path, or None on failure."""
        source_path = db_manager.db_path
        try:
            if not os.path.isfile(source_path):
                log_error("backup", f"database file not found: {source_path}")
                return None
            backup_dir = FILE_PATHS["backup_dir"]
            os.makedirs(backup_dir, exist_ok=True)
            name = f"library_backup_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}.db"
            dest_path = os.path.join(backup_dir, name)
            src = sqlite3.connect(source_path)
            try:
                dst = sqlite3.connect(dest_path)
                try:
                    src.backup(dst)
                finally:
                    dst.close()
            finally:
                src.close()
            log_operation("BACKUP", "system", dest_path)
            return dest_path
        except (sqlite3.Error, OSError) as exc:
            log_error("backup", str(exc))
            return None

    def list_backups(self):
        """Return the sorted list of backup files in data/backup."""
        try:
            pattern = os.path.join(FILE_PATHS["backup_dir"], "library_backup_*.db")
            return sorted(glob.glob(pattern))
        except OSError as exc:
            log_error("list_backups", str(exc))
            return []

    def restore_database(self, backup_path):
        """Restore the database from a backup file. Returns True on success."""
        try:
            if not os.path.isfile(backup_path):
                log_error("restore", f"backup file not found: {backup_path}")
                return False
            check = sqlite3.connect(backup_path)
            try:
                tables = check.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'user'").fetchall()
            finally:
                check.close()
            if not tables:
                log_error("restore", f"not a library backup: {backup_path}")
                return False

            # Keep a safety copy of the current data before overwriting it.
            self.backup_database()
            db_manager.reset_pool()
            src = sqlite3.connect(backup_path)
            try:
                dst = sqlite3.connect(db_manager.db_path)
                try:
                    src.backup(dst)
                finally:
                    dst.close()
            finally:
                src.close()
            db_manager.reset_pool()
            log_system_event("RESTORE", f"restored from {backup_path}")
            return True
        except (DB_ERRORS, Exception) as exc:
            log_error("restore", str(exc))
            return False

    def _loop(self, interval):
        while not self._stop_event.wait(interval):
            self.backup_database()

    def start_auto_backup(self, interval=AUTO_BACKUP_INTERVAL_SECONDS):
        """Start the periodic automatic backup thread. Returns False if already running."""
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return False
            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._loop, args=(interval,), daemon=True, name="auto-backup")
            self._thread.start()
        log_system_event("AUTO_BACKUP_START", f"interval={interval}s")
        return True

    def stop_auto_backup(self):
        self._stop_event.set()
        log_system_event("AUTO_BACKUP_STOP", "automatic backup stopped")


backup_service = BackupService()
