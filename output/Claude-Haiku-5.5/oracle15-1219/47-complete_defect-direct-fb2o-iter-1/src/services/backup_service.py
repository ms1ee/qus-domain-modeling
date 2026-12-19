"""Database backup, recovery and periodic automatic backups."""

import glob
import os
import sqlite3
import threading
import time

from config.settings import FILE_PATHS, BACKUP_INTERVAL_SECONDS
from utils.database import db_manager
from utils.logger import log_error, log_operation, log_system_event

REQUIRED_TABLES = {"user", "book", "user_book"}


class BackupService:
    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None

    @staticmethod
    def _copy_database(src_path, dst_path):
        src = sqlite3.connect(src_path)
        dst = sqlite3.connect(dst_path)
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()

    def backup_database(self):
        """Create a timestamped backup in data/backup. Returns the file path or None."""
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            stamp = time.strftime("%Y%m%d_%H%M%S")
            dest = os.path.join(FILE_PATHS["backup_dir"], f"library_backup_{stamp}.db")
            self._copy_database(db_manager.db_path, dest)
            log_system_event("BACKUP", f"backup created: {dest}")
            return dest
        except (OSError, sqlite3.Error) as exc:
            log_error("BACKUP", str(exc))
            return None

    def list_backups(self):
        pattern = os.path.join(FILE_PATHS["backup_dir"], "library_backup_*.db")
        return sorted(glob.glob(pattern))

    def restore_database(self, backup_path):
        """Restore the database from a backup file. Returns (success, message)."""
        backup_path = (backup_path or "").strip()
        if not backup_path or not os.path.isfile(backup_path):
            return False, "Backup file not found."
        try:
            check = sqlite3.connect(backup_path)
            try:
                tables = {r[0] for r in check.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            finally:
                check.close()
        except sqlite3.DatabaseError:
            return False, "The selected file is not a valid SQLite backup."
        missing = REQUIRED_TABLES - tables
        if missing:
            return False, f"The backup is missing required table(s): {', '.join(sorted(missing))}."

        safety_copy = self.backup_database()
        try:
            db_manager.close_all()
            self._copy_database(backup_path, db_manager.db_path)
            db_manager.close_all()
        except (OSError, sqlite3.Error) as exc:
            log_error("RESTORE", str(exc))
            return False, "Restore failed. The database may be unchanged; see logs/system.log."
        log_operation("RESTORE", None, f"restored from {backup_path}")
        msg = "Database restored successfully."
        if safety_copy:
            msg += f" A safety copy of the previous data was saved to {safety_copy}."
        return True, msg

    def start_periodic_backup(self, interval_seconds=BACKUP_INTERVAL_SECONDS):
        """Start a background thread that creates a backup every interval."""
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._periodic_loop, args=(interval_seconds,),
                                        name="periodic-backup", daemon=True)
        self._thread.start()
        log_system_event("BACKUP_SCHEDULE", f"periodic backup every {interval_seconds} seconds")

    def _periodic_loop(self, interval_seconds):
        while not self._stop_event.wait(interval_seconds):
            self.backup_database()

    def stop_periodic_backup(self):
        self._stop_event.set()


backup_service = BackupService()
