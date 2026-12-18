"""Database backup, recovery and periodic automatic backup."""

import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import FILE_PATHS, LIBRARY_RULES
from utils.database import db_manager
from utils.logger import log_error, log_operation, log_system_event

REQUIRED_TABLES = {"user", "book", "user_book"}


class BackupManager:
    """Creates, lists, restores and periodically generates database backups."""

    def __init__(self, backup_dir=None):
        self.backup_dir = backup_dir or FILE_PATHS["backup_dir"]
        self._stop_event = threading.Event()
        self._thread = None

    @staticmethod
    def _copy_database(source, target):
        if not os.path.isfile(source):
            raise FileNotFoundError(f"Database file not found: {source}")
        src = sqlite3.connect(source, timeout=10)
        try:
            dst = sqlite3.connect(target, timeout=10)
            try:
                src.backup(dst)
            finally:
                dst.close()
        finally:
            src.close()

    @staticmethod
    def _is_valid_backup(path):
        conn = None
        try:
            conn = sqlite3.connect(path, timeout=5)
            rows = conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
            return REQUIRED_TABLES.issubset({row[0] for row in rows})
        except sqlite3.Error as exc:
            log_error("RESTORE_VALIDATE", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def create_backup(self):
        """Create library_backup_<timestamp>.db in data/backup. Returns the path or None."""
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        target = os.path.join(self.backup_dir, f"library_backup_{stamp}.db")
        try:
            os.makedirs(self.backup_dir, exist_ok=True)
            self._copy_database(db_manager.db_path, target)
        except (OSError, sqlite3.Error) as exc:
            log_error("BACKUP", str(exc))
            print(f"[BACKUP] Backup failed: {exc}")
            return None
        log_operation("BACKUP", "system", f"backup created: {target}")
        return target

    def list_backups(self):
        """Return the sorted list of backup file paths."""
        pattern = os.path.join(self.backup_dir, "library_backup_*.db")
        try:
            return sorted(glob.glob(pattern))
        except OSError:
            return []

    def restore_backup(self, backup_path):
        """Replace the current database with a backup file. Returns True on success."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("RESTORE", f"backup file not found: {backup_path}")
            print(f"[BACKUP] Backup file not found: {backup_path}")
            return False
        if not self._is_valid_backup(backup_path):
            print("[BACKUP] The selected file is not a valid library backup.")
            return False
        try:
            self.create_backup()  # safety copy of the current state
            db_manager.close_all()
            self._copy_database(backup_path, db_manager.db_path)
            db_manager.initialize_schema()
        except (OSError, sqlite3.Error) as exc:
            log_error("RESTORE", str(exc))
            print(f"[BACKUP] Restore failed: {exc}")
            return False
        log_operation("RESTORE", "system", f"database restored from {backup_path}")
        return True

    def start_periodic_backup(self, interval_seconds=None):
        """Start a daemon thread that creates a backup every interval."""
        if self._thread is not None and self._thread.is_alive():
            return self._thread
        interval = interval_seconds or LIBRARY_RULES["backup_interval_seconds"]
        self._stop_event.clear()

        def worker():
            while not self._stop_event.wait(interval):
                self.create_backup()

        self._thread = threading.Thread(target=worker, name="periodic-backup", daemon=True)
        self._thread.start()
        log_system_event("BACKUP_SCHEDULE", f"periodic backup every {interval} seconds")
        return self._thread

    def stop_periodic_backup(self):
        self._stop_event.set()


backup_manager = BackupManager()
