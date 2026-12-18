"""Data backup, recovery and periodic automatic backups."""
import datetime
import glob
import os
import sqlite3
import threading

from config.settings import BACKUP_INTERVAL_HOURS, DB_TIMEOUT_SECONDS, FILE_PATHS
from services.auth_service import current_actor
from utils.database import db_manager, init_database
from utils.logger import log_error, log_operation


class BackupService:
    """Creates and restores SQLite backups in data/backup."""

    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None
        self.interval_hours = BACKUP_INTERVAL_HOURS

    def backup_database(self):
        """Create library_backup_<timestamp>.db. Returns the path or None."""
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            target = os.path.join(FILE_PATHS["backup_dir"], f"library_backup_{stamp}.db")
            source = sqlite3.connect(db_manager.db_path, timeout=DB_TIMEOUT_SECONDS)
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
        log_operation("BACKUP", current_actor(), f"created {target}")
        return target

    def list_backups(self):
        """Return backup file paths sorted from oldest to newest."""
        try:
            pattern = os.path.join(FILE_PATHS["backup_dir"], "library_backup_*.db")
            return sorted(glob.glob(pattern))
        except OSError as exc:
            log_error("BACKUP_LIST", str(exc))
            return []

    def restore_database(self, backup_path):
        """Restore the live database from a backup file. Returns True on success."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("RESTORE", f"backup file not found: {backup_path}")
            return False
        try:
            check = sqlite3.connect(backup_path)
            try:
                check.execute("SELECT COUNT(*) FROM user").fetchone()
            finally:
                check.close()
            db_manager.reset_pool()
            source = sqlite3.connect(backup_path)
            try:
                destination = sqlite3.connect(db_manager.db_path, timeout=DB_TIMEOUT_SECONDS)
                try:
                    source.backup(destination)
                finally:
                    destination.close()
            finally:
                source.close()
            init_database(verbose=False)
        except (OSError, sqlite3.Error) as exc:
            log_error("RESTORE", str(exc))
            return False
        log_operation("RESTORE", current_actor(), f"restored from {backup_path}")
        return True

    def _loop(self, seconds):
        while not self._stop_event.wait(seconds):
            self.backup_database()

    def start_auto_backup(self, interval_hours=None):
        """Start a daemon thread that backs up periodically."""
        if interval_hours is not None:
            self.interval_hours = interval_hours
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._loop, args=(self.interval_hours * 3600,),
            daemon=True, name="auto-backup",
        )
        self._thread.start()

    def stop_auto_backup(self):
        self._stop_event.set()

    def auto_backup_running(self):
        return self._thread is not None and self._thread.is_alive()


backup_service = BackupService()
