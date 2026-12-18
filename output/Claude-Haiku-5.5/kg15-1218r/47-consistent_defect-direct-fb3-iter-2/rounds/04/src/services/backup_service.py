"""Database backup, recovery and periodic automatic backups."""

import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_INTERVAL_SECONDS, FILE_PATHS
from utils.database import db_manager
from utils.logger import get_current_actor, log_error, log_operation, log_system_event


class BackupService:
    """Creates and restores SQLite backups in data/backup."""

    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None

    def backup_database(self):
        """Create a library_backup_*.db file. Returns its path, or None on failure."""
        target = None
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            target = os.path.join(FILE_PATHS["backup_dir"], f"library_backup_{stamp}.db")
            source = sqlite3.connect(db_manager.db_path)
            try:
                destination = sqlite3.connect(target)
                try:
                    source.backup(destination)
                finally:
                    destination.close()
            finally:
                source.close()
        except (OSError, sqlite3.Error) as exc:
            log_error("BACKUP", str(exc))
            return None
        log_system_event("BACKUP", f"Database backed up to {target}")
        return target

    def restore_database(self, backup_path):
        """Restore the live database from a backup file. Returns True on success."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("RESTORE", f"Backup file not found: {backup_path}")
            return False
        try:
            db_manager.close_all()
            source = sqlite3.connect(backup_path)
            try:
                destination = sqlite3.connect(db_manager.db_path)
                try:
                    source.backup(destination)
                finally:
                    destination.close()
            finally:
                source.close()
        except (OSError, sqlite3.Error) as exc:
            log_error("RESTORE", str(exc))
            return False
        log_operation("RESTORE", get_current_actor(), f"Database restored from {backup_path}")
        return True

    def list_backups(self):
        try:
            pattern = os.path.join(FILE_PATHS["backup_dir"], "library_backup_*.db")
            return sorted(glob.glob(pattern))
        except OSError as exc:
            log_error("BACKUP_LIST", str(exc))
            return []

    def start_periodic_backup(self, interval_seconds=BACKUP_INTERVAL_SECONDS):
        """Start a daemon thread that backs up the database periodically."""
        if self._thread is not None and self._thread.is_alive():
            return

        def loop():
            while not self._stop_event.wait(interval_seconds):
                self.backup_database()

        self._thread = threading.Thread(target=loop, name="periodic-backup", daemon=True)
        self._thread.start()
        log_system_event("BACKUP_SCHEDULE", f"Periodic backup every {interval_seconds} seconds")

    def stop_periodic_backup(self):
        self._stop_event.set()


backup_service = BackupService()
