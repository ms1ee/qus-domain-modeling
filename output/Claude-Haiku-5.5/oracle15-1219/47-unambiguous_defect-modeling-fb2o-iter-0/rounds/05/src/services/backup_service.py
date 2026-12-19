"""Backup and recovery service with periodic automatic backups."""
import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_INTERVAL_SECONDS, FILE_PATHS
from utils.database import db_manager, init_database
from utils.logger import log_error, log_system_event

SQLITE_HEADER = b"SQLite format 3\x00"


class BackupService:
    """Creates, lists and restores database backups in data/backup."""

    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None
        self._lock = threading.Lock()
        self.last_backup_path = None

    @staticmethod
    def _timestamp():
        return datetime.now().strftime("%Y%m%d_%H%M%S")

    @staticmethod
    def _copy_database(source_path, dest_path):
        if not os.path.isfile(source_path):
            raise FileNotFoundError(f"Database file not found: {source_path}")
        source = sqlite3.connect(source_path, timeout=10)
        dest = None
        try:
            dest = sqlite3.connect(dest_path, timeout=10)
            source.backup(dest)
        finally:
            if dest is not None:
                dest.close()
            source.close()

    def backup_database(self):
        """Create a timestamped backup file. Returns the backup path or None on failure."""
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            dest = os.path.join(FILE_PATHS["backup_dir"], f"library_backup_{self._timestamp()}.db")
            self._copy_database(db_manager.db_path, dest)
            self.last_backup_path = dest
            log_system_event("backup", f"created {dest}")
            return dest
        except (sqlite3.Error, OSError) as exc:
            log_error("backup_database", str(exc))
            return None

    @staticmethod
    def _is_sqlite_file(path):
        try:
            with open(path, "rb") as handle:
                return handle.read(16) == SQLITE_HEADER
        except OSError:
            return False

    def restore_database(self, backup_path):
        """Restore the database from a backup file. A safety backup of the current data is made first."""
        try:
            path = (backup_path or "").strip()
            if not path or not os.path.isfile(path):
                raise FileNotFoundError(f"Backup file not found: {path}")
            if not self._is_sqlite_file(path):
                log_error("restore_database", f"not a valid SQLite backup: {path}")
                return False
            self.backup_database()
            self._copy_database(path, db_manager.db_path)
            init_database(verbose=False)
            log_system_event("restore", f"restored from {path}")
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("restore_database", str(exc))
            return False

    def list_backups(self):
        pattern = os.path.join(FILE_PATHS["backup_dir"], "library_backup_*.db")
        return sorted(glob.glob(pattern))

    def start_auto_backup(self, interval_seconds=BACKUP_INTERVAL_SECONDS):
        """Start a background thread that backs up the database periodically."""
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return False
            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._auto_loop, args=(interval_seconds,), name="auto-backup", daemon=True
            )
            self._thread.start()
        log_system_event("auto_backup", f"started interval={interval_seconds}s")
        return True

    def _auto_loop(self, interval_seconds):
        while not self._stop_event.wait(interval_seconds):
            self.backup_database()

    def stop_auto_backup(self):
        self._stop_event.set()


backup_service = BackupService()
