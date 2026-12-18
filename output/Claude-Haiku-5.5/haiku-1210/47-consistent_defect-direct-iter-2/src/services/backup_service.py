"""Database backup, restore and periodic automatic backup."""
import glob
import os
import sqlite3
import threading
from datetime import datetime

from config import settings
from utils.database import db_manager
from utils.errors import DatabaseError
from utils.logger import log_error, log_operation, log_system_event

BACKUP_PATTERN = "library_backup_*.db"


class BackupService:
    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None

    @staticmethod
    def _backup_dir():
        directory = settings.FILE_PATHS["backup_dir"]
        os.makedirs(directory, exist_ok=True)
        return directory

    @staticmethod
    def _copy_database(source_path, target_path):
        """Copy a whole SQLite database using the online backup API."""
        source = sqlite3.connect(source_path)
        target = sqlite3.connect(target_path)
        try:
            source.backup(target)
        finally:
            target.close()
            source.close()

    def backup_database(self):
        """Create a timestamped backup in data/backup. Returns the file path or None."""
        try:
            directory = self._backup_dir()
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            destination = os.path.join(directory, f"library_backup_{stamp}.db")
            counter = 1
            while os.path.exists(destination):
                destination = os.path.join(directory, f"library_backup_{stamp}_{counter}.db")
                counter += 1
            self._copy_database(db_manager.db_path, destination)
            log_operation("BACKUP", "system", f"database backed up to {destination}")
            return destination
        except (OSError, sqlite3.Error) as exc:
            log_error("BACKUP", str(exc))
            return None

    def list_backups(self):
        """Return the sorted list of backup file paths."""
        try:
            return sorted(glob.glob(os.path.join(self._backup_dir(), BACKUP_PATTERN)))
        except OSError as exc:
            log_error("BACKUP_LIST", str(exc))
            return []

    def restore_database(self, backup_path):
        """Restore the database from a backup file. A safety backup is made first."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("RESTORE", f"backup file not found: {backup_path}")
            return False
        if self.backup_database() is None:
            log_error("RESTORE", "safety backup failed; restore aborted")
            return False
        try:
            db_manager.close_all()
            self._copy_database(backup_path, db_manager.db_path)
            db_manager.initialize()
            log_operation("RESTORE", "system", f"database restored from {backup_path}")
            return True
        except (OSError, sqlite3.Error, DatabaseError) as exc:
            log_error("RESTORE", str(exc))
            return False

    def start_periodic_backup(self, interval_hours=None):
        """Start a daemon thread that backs up the database periodically."""
        if self._thread is not None and self._thread.is_alive():
            return False
        seconds = (interval_hours or settings.BACKUP_INTERVAL_HOURS) * 3600
        self._stop_event.clear()

        def _loop():
            while not self._stop_event.wait(seconds):
                self.backup_database()

        self._thread = threading.Thread(target=_loop, name="periodic-backup", daemon=True)
        self._thread.start()
        log_system_event("BACKUP_SCHEDULER", f"automatic backup every {seconds / 3600:g} hour(s)")
        return True

    def stop_periodic_backup(self):
        self._stop_event.set()


backup_service = BackupService()
