"""Database backup, recovery and periodic automatic backups."""
import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import APP_SETTINGS, FILE_PATHS
from utils.database import DatabaseError, db_manager
from utils.logger import log_error, log_operation, log_system_event

BACKUP_PATTERN = "library_backup_*.db"
REQUIRED_TABLES = {"user", "book", "user_book"}


class BackupService:
    """Creates and restores SQLite backups stored in data/backup."""

    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None

    def create_backup(self):
        """Copy the live database into data/backup. Returns the backup path or None."""
        try:
            backup_dir = FILE_PATHS["backup_dir"]
            os.makedirs(backup_dir, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            destination = os.path.join(backup_dir, f"library_backup_{stamp}.db")
            with db_manager.write_lock:
                source = sqlite3.connect(db_manager.db_path)
                try:
                    target = sqlite3.connect(destination)
                    try:
                        source.backup(target)
                    finally:
                        target.close()
                finally:
                    source.close()
            log_operation("backup", "system", f"created {destination}")
            return destination
        except (OSError, sqlite3.Error) as exc:
            log_error("create_backup", str(exc))
            return None

    def list_backups(self):
        """Return the sorted list of backup files."""
        return sorted(glob.glob(os.path.join(FILE_PATHS["backup_dir"], BACKUP_PATTERN)))

    def restore_backup(self, backup_path):
        """Restore the database from a backup file. Returns (success, message)."""
        if not backup_path or not os.path.isfile(backup_path):
            return False, "Backup file not found."
        try:
            check = sqlite3.connect(backup_path)
            try:
                tables = {row[0] for row in check.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                integrity = check.execute("PRAGMA quick_check").fetchone()[0]
            finally:
                check.close()
        except sqlite3.Error:
            return False, "The selected file is not a valid SQLite database."
        if integrity != "ok" or not REQUIRED_TABLES <= tables:
            return False, "The backup does not contain the library tables (user, book, user_book)."
        safety = self.create_backup()
        try:
            db_manager.restore_from_file(backup_path)
        except (DatabaseError, sqlite3.Error, OSError) as exc:
            log_error("restore_backup", str(exc))
            return False, "Restore failed. The current data was kept."
        log_operation("restore", "system", f"restored from {backup_path}")
        return True, f"Database restored from {os.path.basename(backup_path)}. " \
                     f"Safety backup: {safety or 'not created'}."

    def start_auto_backup(self, interval_hours=None):
        """Start a daemon thread that creates a backup periodically."""
        if self._thread is not None and self._thread.is_alive():
            return False
        hours = interval_hours or APP_SETTINGS["backup_interval_hours"]
        seconds = max(60.0, hours * 3600.0)
        self._stop_event.clear()

        def worker():
            while not self._stop_event.wait(seconds):
                try:
                    self.create_backup()
                except Exception as exc:  # noqa: BLE001
                    log_error("auto_backup", str(exc))

        self._thread = threading.Thread(target=worker, name="auto-backup", daemon=True)
        self._thread.start()
        log_system_event("auto_backup", f"scheduled every {hours} hour(s)")
        return True

    def stop_auto_backup(self):
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=2)
            self._thread = None


backup_service = BackupService()
