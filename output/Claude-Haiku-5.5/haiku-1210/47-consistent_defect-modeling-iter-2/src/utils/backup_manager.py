"""Database backup, restore and periodic automatic backup."""
import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_INTERVAL_SECONDS, FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_operation, log_system_event

BACKUP_GLOB = "library_backup_*.db"


class BackupManager:
    """Creates and restores SQLite backups stored in data/backup."""

    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None
        self._thread_lock = threading.Lock()

    @property
    def backup_dir(self):
        return FILE_PATHS["backup_dir"]

    def _copy_database(self, source_path, target_path):
        source = sqlite3.connect(source_path)
        try:
            target = sqlite3.connect(target_path)
            try:
                source.backup(target)
            finally:
                target.close()
        finally:
            source.close()

    def create_backup(self):
        """Create a timestamped backup file. Returns the file path or None on failure."""
        try:
            os.makedirs(self.backup_dir, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            path = os.path.join(self.backup_dir, f"library_backup_{stamp}.db")
            self._copy_database(db_manager.db_path, path)
            log_operation("BACKUP_CREATE", "system", f"Backup saved to {path}")
            return path
        except (OSError, sqlite3.Error) as exc:
            log_error("BACKUP_CREATE", str(exc))
            return None

    def list_backups(self):
        """Return backup file paths, newest first."""
        return sorted(glob.glob(os.path.join(self.backup_dir, BACKUP_GLOB)), reverse=True)

    def restore_backup(self, backup_path):
        """Restore the database from backup_path. Returns True on success, False otherwise."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("BACKUP_RESTORE", f"Backup file not found: {backup_path}")
            return False
        try:
            check = sqlite3.connect(backup_path)
            try:
                check.execute("SELECT COUNT(*) FROM sqlite_master").fetchone()
            finally:
                check.close()
        except sqlite3.Error as exc:
            log_error("BACKUP_RESTORE", f"Invalid backup file: {exc}")
            return False

        # Keep a safety copy of the current data before overwriting it.
        self.create_backup()
        db_manager.close_all()
        try:
            self._copy_database(backup_path, db_manager.db_path)
        except (OSError, sqlite3.Error) as exc:
            log_error("BACKUP_RESTORE", str(exc))
            return False
        log_operation("BACKUP_RESTORE", "system", f"Database restored from {backup_path}")
        return True

    def start_periodic_backup(self, interval_seconds=BACKUP_INTERVAL_SECONDS):
        """Start a background thread that creates a backup every interval_seconds."""
        with self._thread_lock:
            if self._thread is not None and self._thread.is_alive():
                return False
            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._periodic_loop, args=(interval_seconds,),
                name="periodic-backup", daemon=True,
            )
            self._thread.start()
        log_system_event("BACKUP_SCHEDULED", f"Periodic backup every {interval_seconds} seconds")
        return True

    def _periodic_loop(self, interval_seconds):
        while not self._stop_event.wait(interval_seconds):
            self.create_backup()

    def stop_periodic_backup(self):
        self._stop_event.set()

    def is_periodic_running(self):
        return self._thread is not None and self._thread.is_alive()


backup_manager = BackupManager()
