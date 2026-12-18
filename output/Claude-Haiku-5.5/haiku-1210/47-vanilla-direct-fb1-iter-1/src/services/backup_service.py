"""Database backup, restore and periodic automatic backup."""
import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_INTERVAL_HOURS, FILE_PATHS
from utils.database import db_manager, init_database
from utils.logger import log_error, log_system_event

SQLITE_HEADER = b"SQLite format 3\x00"


class BackupService:
    """Creates and restores SQLite backups in data/backup."""

    def __init__(self):
        self._stop_event = None
        self._thread = None

    def _copy_database(self, source, destination):
        source_conn = sqlite3.connect(source, timeout=10)
        try:
            dest_conn = sqlite3.connect(destination, timeout=10)
            try:
                source_conn.backup(dest_conn)
            finally:
                dest_conn.close()
        finally:
            source_conn.close()

    def create_backup(self):
        """Create a timestamped backup. Returns the backup path, or None on failure."""
        destination = None
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            destination = os.path.join(
                FILE_PATHS["backup_dir"], f"library_backup_{datetime.now():%Y%m%d_%H%M%S}.db"
            )
            self._copy_database(db_manager.db_path, destination)
        except (OSError, sqlite3.Error) as exc:
            log_error("BACKUP", str(exc))
            return None
        log_system_event("BACKUP", f"Backup created: {destination}")
        return destination

    def list_backups(self):
        try:
            return sorted(glob.glob(os.path.join(FILE_PATHS["backup_dir"], "library_backup_*.db")))
        except OSError:
            return []

    def restore_backup(self, path):
        """Restore the database from a backup file. Returns (bool, message)."""
        if not path or not os.path.isfile(path):
            return False, "Backup file not found."
        try:
            with open(path, "rb") as handle:
                header = handle.read(16)
        except PermissionError:
            log_error("RESTORE", f"Permission denied reading {path}")
            return False, "Permission denied while reading the backup file."
        except OSError as exc:
            log_error("RESTORE", str(exc))
            return False, "The backup file could not be read."
        if header != SQLITE_HEADER:
            return False, "The selected file is not a valid SQLite backup."
        safety_copy = self.create_backup()
        db_manager.close_all()
        try:
            self._copy_database(path, db_manager.db_path)
        except (OSError, sqlite3.Error) as exc:
            log_error("RESTORE", str(exc))
            return False, "Restore failed. See the system log for details."
        init_database()
        log_system_event("RESTORE", f"Database restored from {path}")
        message = "Database restored successfully."
        if safety_copy:
            message += f" The previous database was saved to {safety_copy}."
        return True, message

    def start_periodic_backup(self, interval_hours=BACKUP_INTERVAL_HOURS):
        """Start a daemon thread that backs up the database at the given interval."""
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event = threading.Event()
        stop_event = self._stop_event
        interval_seconds = max(float(interval_hours), 0.01) * 3600

        def run():
            while not stop_event.wait(interval_seconds):
                self.create_backup()

        self._thread = threading.Thread(target=run, name="periodic-backup", daemon=True)
        self._thread.start()
        log_system_event("BACKUP_SCHEDULE", f"Automatic backup every {interval_hours} hour(s)")

    def stop_periodic_backup(self):
        if self._stop_event is not None:
            self._stop_event.set()


backup_service = BackupService()
