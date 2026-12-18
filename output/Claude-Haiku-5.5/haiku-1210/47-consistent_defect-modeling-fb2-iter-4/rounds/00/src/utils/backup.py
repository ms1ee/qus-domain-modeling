"""Database backup, restore and periodic automatic backup."""
import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import FILE_PATHS
from utils.database import db_manager, init_database
from utils.logger import log_error, log_operation, log_system_event


class BackupManager:
    """Creates library_backup_*.db files in data/backup and restores them."""

    def __init__(self, backup_dir):
        self.backup_dir = backup_dir
        self._stop_event = threading.Event()
        self._thread = None

    @staticmethod
    def _copy_database(source_path, target_path):
        """Copy the SQLite database at source_path into target_path using the backup API."""
        source = sqlite3.connect(source_path, timeout=10)
        try:
            destination = sqlite3.connect(target_path, timeout=10)
            try:
                source.backup(destination)
            finally:
                destination.close()
        finally:
            source.close()

    def create_backup(self):
        """Create a backup file and return its path, or None on failure."""
        target = None
        try:
            os.makedirs(self.backup_dir, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            target = os.path.join(self.backup_dir, f"library_backup_{stamp}.db")
            self._copy_database(db_manager.db_path, target)
        except (OSError, sqlite3.Error) as exc:
            log_error("BACKUP", f"backup failed: {exc}")
            return None
        log_operation("BACKUP", "system", f"backup created: {target}")
        return target

    def list_backups(self) -> list[str]:
        """Return backup files, newest first."""
        pattern = os.path.join(self.backup_dir, "library_backup_*.db")
        return sorted(glob.glob(pattern), reverse=True)

    def restore_backup(self, backup_path) -> bool:
        """Restore the database from backup_path. Returns True on success."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("RESTORE", f"backup file not found: {backup_path}")
            return False
        try:
            check = sqlite3.connect(backup_path, timeout=10)
            try:
                result = check.execute("PRAGMA integrity_check").fetchone()
            finally:
                check.close()
            if not result or result[0] != "ok":
                log_error("RESTORE", f"backup failed integrity check: {backup_path}")
                return False
            self.create_backup()  # safety copy of the current data
            db_manager.close_all()
            self._copy_database(backup_path, db_manager.db_path)
        except (OSError, sqlite3.Error) as exc:
            log_error("RESTORE", f"restore failed: {exc}")
            return False
        init_database()
        log_operation("RESTORE", "system", f"database restored from {backup_path}")
        return True

    def start_periodic_backup(self, interval_seconds):
        """Start a daemon thread that creates a backup every interval_seconds."""
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()

        def _worker():
            while not self._stop_event.wait(interval_seconds):
                self.create_backup()

        self._thread = threading.Thread(target=_worker, name="auto-backup", daemon=True)
        self._thread.start()
        log_system_event("BACKUP_SCHEDULE", f"automatic backup every {interval_seconds} seconds")

    def stop_periodic_backup(self):
        """Stop the automatic backup thread."""
        self._stop_event.set()


backup_manager = BackupManager(FILE_PATHS["backup_dir"])
