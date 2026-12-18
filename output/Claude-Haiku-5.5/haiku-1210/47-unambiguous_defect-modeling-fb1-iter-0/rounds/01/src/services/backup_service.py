"""Data backup, recovery and periodic automatic backup."""
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_INTERVAL_HOURS, FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_system_event

BACKUP_PREFIX = "library_backup_"


class BackupService:
    def __init__(self):
        self._stop_event = None

    @staticmethod
    def _copy_database(source_path, target_path):
        source = sqlite3.connect(source_path, timeout=10)
        target = sqlite3.connect(target_path)
        try:
            source.backup(target)
        finally:
            target.close()
            source.close()

    def backup_database(self):
        """Create a timestamped backup in data/backup. Returns the path or None."""
        try:
            if not os.path.isfile(db_manager.db_path):
                raise OSError("database file not found")
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            destination = os.path.join(FILE_PATHS["backup_dir"], f"{BACKUP_PREFIX}{stamp}.db")
            self._copy_database(db_manager.db_path, destination)
            log_system_event("backup", f"created {destination}")
            return destination
        except (OSError, sqlite3.Error) as exc:
            log_error("backup", str(exc))
            return None

    def list_backups(self):
        """Backup files sorted newest first."""
        directory = FILE_PATHS["backup_dir"]
        try:
            if not os.path.isdir(directory):
                return []
            files = [os.path.join(directory, name) for name in os.listdir(directory)
                     if name.startswith(BACKUP_PREFIX) and name.endswith(".db")]
            return sorted(files, reverse=True)
        except OSError as exc:
            log_error("list_backups", str(exc))
            return []

    def restore_database(self, backup_path):
        """Restore the database from a backup file. Returns (success, message)."""
        path = (backup_path or "").strip().strip('"')
        if not path or not os.path.isfile(path):
            return False, "Backup file not found."
        try:
            check = sqlite3.connect(path)
            try:
                row = check.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'user'").fetchone()
            finally:
                check.close()
            if row is None:
                return False, "The file is not a valid library backup (missing user table)."
            self.backup_database()  # keep a safety copy of the current data
            db_manager.close_all()
            self._copy_database(path, db_manager.db_path)
        except (OSError, sqlite3.Error) as exc:
            log_error("restore", str(exc))
            return False, f"Restore failed: {exc}"
        log_system_event("restore", f"restored from {path}")
        return True, "Database restored successfully from the selected backup."

    def start_periodic_backup(self, interval_hours=BACKUP_INTERVAL_HOURS):
        """Start a daemon thread that creates a backup every interval_hours."""
        stop_event = threading.Event()
        interval_seconds = max(float(interval_hours), 0.01) * 3600

        def _worker():
            while not stop_event.wait(interval_seconds):
                self.backup_database()

        thread = threading.Thread(target=_worker, name="periodic-backup", daemon=True)
        thread.start()
        self._stop_event = stop_event
        log_system_event("periodic_backup", f"scheduled every {interval_hours} hour(s)")
        return thread

    def stop_periodic_backup(self):
        if self._stop_event is not None:
            self._stop_event.set()


backup_service = BackupService()
