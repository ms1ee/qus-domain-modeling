"""Database backup, restore and periodic automatic backup."""
import glob
import os
import shutil
import sqlite3
import threading
import time
from datetime import datetime

from config.settings import AUTO_BACKUP_INTERVAL_HOURS, FILE_PATHS
from utils.database import db_manager, init_database
from utils.errors import friendly_file_error
from utils.logger import log_error, log_operation, log_system_event

BACKUP_PATTERN = "library_backup_*.db"


class BackupService:
    """Creates, lists and restores SQLite backups in data/backup."""

    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None
        self._lock = threading.Lock()

    def backup_database(self):
        """Create a timestamped backup. Returns the backup path or None."""
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            target = os.path.join(
                FILE_PATHS["backup_dir"], f"library_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db")
            with self._lock:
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
            print(f"  [Error] Backup failed: {friendly_file_error(exc) if isinstance(exc, OSError) else 'database error.'}")
            return None
        log_operation("BACKUP", "system", f"backup created: {target}")
        return target

    def list_backups(self):
        """Sorted list of backup file paths (oldest first)."""
        return sorted(glob.glob(os.path.join(FILE_PATHS["backup_dir"], BACKUP_PATTERN)))

    def restore_database(self, backup_path):
        """Restore the database from a backup file. Returns True on success, False otherwise."""
        if not backup_path or not os.path.isfile(backup_path):
            print("  [Error] Backup file not found.")
            return False
        try:
            check = sqlite3.connect(backup_path)
            try:
                result = check.execute("PRAGMA integrity_check").fetchone()
            finally:
                check.close()
            if not result or result[0] != "ok":
                print("  [Error] The selected file is not a valid database backup.")
                return False
            if os.path.exists(db_manager.db_path):
                self.backup_database()  # Safety snapshot of the current data.
            db_manager.close_all()
            shutil.copyfile(backup_path, db_manager.db_path)
        except (OSError, sqlite3.Error) as exc:
            log_error("RESTORE", str(exc))
            print("  [Error] Restore failed. The current database was left unchanged where possible.")
            return False
        init_database()
        log_operation("RESTORE", "system", f"restored from {backup_path}")
        return True

    def _latest_backup_mtime(self):
        files = self.list_backups()
        if not files:
            return None
        try:
            return max(os.path.getmtime(path) for path in files)
        except OSError:
            return None

    def _auto_backup_loop(self, interval_seconds):
        latest = self._latest_backup_mtime()
        if latest is None or time.time() - latest >= interval_seconds:
            self.backup_database()
        while not self._stop_event.wait(interval_seconds):
            self.backup_database()

    def start_auto_backup(self, interval_hours=AUTO_BACKUP_INTERVAL_HOURS):
        """Start a background thread that backs up the database periodically."""
        if self._thread is not None and self._thread.is_alive():
            return
        interval_seconds = max(1, interval_hours) * 3600
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._auto_backup_loop, args=(interval_seconds,), name="auto-backup", daemon=True)
        self._thread.start()
        log_system_event("AUTO_BACKUP", f"started, interval {interval_hours} hour(s)")

    def stop_auto_backup(self):
        self._stop_event.set()


backup_service = BackupService()
