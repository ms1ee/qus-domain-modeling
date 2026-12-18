"""Database backup, restore and periodic automatic backup (files in data/backup)."""
import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_INTERVAL_SECONDS, FILE_PATHS, ensure_directories
from utils.database import db_manager, init_database
from utils.logger import log_error, log_operation


class BackupManager:
    """Creates and restores SQLite backups using the online backup API."""

    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None

    @staticmethod
    def _copy_database(src_path, dst_path):
        src = sqlite3.connect(src_path, timeout=10)
        dst = sqlite3.connect(dst_path)
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()

    def backup_database(self):
        """Create library_backup_*.db in data/backup. Returns the file path or None."""
        try:
            ensure_directories()
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            name = f"library_backup_{datetime.now():%Y%m%d_%H%M%S_%f}.db"
            target = os.path.join(FILE_PATHS["backup_dir"], name)
            self._copy_database(db_manager.db_path, target)
            log_operation("BACKUP", "system", f"backup created: {target}")
            return target
        except (OSError, sqlite3.Error) as exc:
            log_error("BACKUP", str(exc))
            return None

    def list_backups(self):
        pattern = os.path.join(FILE_PATHS["backup_dir"], "library_backup_*.db")
        return sorted(glob.glob(pattern))

    def restore_database(self, backup_path):
        """Restore the database from a backup file. Returns True on success, False otherwise."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("RESTORE", f"backup file not found: {backup_path}")
            return False
        try:
            check = sqlite3.connect(backup_path)
            try:
                result = check.execute("PRAGMA integrity_check").fetchone()
            finally:
                check.close()
            if not result or result[0] != "ok":
                log_error("RESTORE", f"backup failed integrity check: {backup_path}")
                return False

            self.backup_database()  # safety copy of the current database
            db_manager.reset_pool()
            self._copy_database(backup_path, db_manager.db_path)
            db_manager.reset_pool()
            init_database(verbose=False)
            log_operation("RESTORE", "system", f"database restored from {backup_path}")
            return True
        except (OSError, sqlite3.Error) as exc:
            log_error("RESTORE", str(exc))
            return False

    def start_periodic_backup(self, interval=None):
        """Start a daemon thread that creates a backup every interval seconds."""
        if self._thread is not None and self._thread.is_alive():
            return self._thread
        seconds = interval or BACKUP_INTERVAL_SECONDS

        def _loop():
            while not self._stop_event.wait(seconds):
                self.backup_database()

        self._thread = threading.Thread(target=_loop, name="periodic-backup", daemon=True)
        self._thread.start()
        return self._thread

    def stop_periodic_backup(self):
        self._stop_event.set()


backup_manager = BackupManager()
