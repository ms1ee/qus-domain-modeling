"""Data backup and recovery, including periodic automatic backups."""
import datetime
import glob
import os
import sqlite3
import threading

from config.settings import BACKUP_INTERVAL_SECONDS, FILE_PATHS
from services.auth_service import auth_service
from utils.database import db_manager, init_database
from utils.logger import log_error, log_operation

SQLITE_HEADER = b"SQLite format 3\x00"


class BackupService:
    """Creates and restores SQLite database backups in data/backup."""

    def __init__(self):
        self.backup_dir = FILE_PATHS["backup_dir"]
        self._stop_event = threading.Event()
        self._thread = None

    def create_backup(self):
        """Create a backup file library_backup_*.db. Returns the path, or None on failure."""
        try:
            os.makedirs(self.backup_dir, exist_ok=True)
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            path = os.path.join(self.backup_dir, f"library_backup_{stamp}.db")
            source = sqlite3.connect(db_manager.db_path)
            target = sqlite3.connect(path)
            try:
                source.backup(target)
            finally:
                target.close()
                source.close()
            log_operation("backup", auth_service.actor_id(), f"Backup created: {path}")
            return path
        except (OSError, sqlite3.Error) as exc:
            log_error("create_backup", str(exc))
            return None

    def restore_backup(self, backup_path):
        """Restore the database from a backup file. Returns True on success, False otherwise."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("restore_backup", f"Backup file not found: {backup_path}")
            return False
        try:
            with open(backup_path, "rb") as handle:
                header = handle.read(16)
            if header != SQLITE_HEADER:
                log_error("restore_backup", "File is not a valid SQLite backup")
                return False
            self.create_backup()  # safety snapshot of the current data before overwriting
            db_manager.close_all()
            source = sqlite3.connect(backup_path)
            target = sqlite3.connect(db_manager.db_path)
            try:
                source.backup(target)
            finally:
                target.close()
                source.close()
            init_database()
            log_operation("restore", auth_service.actor_id(), f"Database restored from {backup_path}")
            return True
        except (OSError, sqlite3.Error) as exc:
            log_error("restore_backup", str(exc))
            return False

    def list_backups(self) -> list:
        pattern = os.path.join(self.backup_dir, "library_backup_*.db")
        return sorted(glob.glob(pattern))

    def start_periodic_backup(self, interval_seconds=BACKUP_INTERVAL_SECONDS) -> None:
        """Start a daemon thread that creates a backup every interval_seconds."""
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()

        def worker():
            while not self._stop_event.wait(interval_seconds):
                self.create_backup()

        self._thread = threading.Thread(target=worker, name="periodic-backup", daemon=True)
        self._thread.start()

    def stop_periodic_backup(self) -> None:
        self._stop_event.set()


backup_service = BackupService()
