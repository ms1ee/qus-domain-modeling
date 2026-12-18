"""Database backup, restore and periodic automatic backup."""
import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import AUTO_BACKUP_INTERVAL_SECONDS, FILE_PATHS
from services.errors import BusinessError
from utils.database import db_manager, init_database
from utils.logger import log_error, log_operation, log_system_event
from utils.validators import clean_text

BACKUP_PREFIX = "library_backup_"


class BackupService:
    """Creates and restores SQLite backups stored in data/backup."""

    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None
        self._thread_lock = threading.Lock()

    def backup_database(self):
        """Write a consistent copy of the database. Returns the file path or None."""
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            target = os.path.join(FILE_PATHS["backup_dir"], f"{BACKUP_PREFIX}{stamp}.db")
            counter = 1
            while os.path.exists(target):
                target = os.path.join(FILE_PATHS["backup_dir"], f"{BACKUP_PREFIX}{stamp}_{counter}.db")
                counter += 1
            source = sqlite3.connect(db_manager.db_path, timeout=10)
            try:
                destination = sqlite3.connect(target)
                try:
                    source.backup(destination)
                finally:
                    destination.close()
            finally:
                source.close()
            log_operation("BACKUP_CREATE", "system", target)
            return target
        except (sqlite3.Error, OSError) as exc:
            log_error("BACKUP_CREATE", f"{type(exc).__name__}: {exc}")
            return None

    def restore_database(self, backup_path):
        """Restore the database from a backup file. Returns (success, message)."""
        path = clean_text(backup_path)
        if not path or not os.path.isfile(path):
            return False, "Backup file not found."
        try:
            check = sqlite3.connect(path, timeout=5)
            try:
                tables = {row[0] for row in check.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()}
            finally:
                check.close()
            if "user" not in tables or "book" not in tables:
                return False, "The file is not a valid library backup."

            safety_copy = self.backup_database()
            db_manager.close_all()
            source = sqlite3.connect(path, timeout=10)
            try:
                destination = sqlite3.connect(db_manager.db_path, timeout=10)
                try:
                    source.backup(destination)
                finally:
                    destination.close()
            finally:
                source.close()
        except PermissionError as exc:
            log_error("BACKUP_RESTORE", f"permission denied: {exc}")
            return False, "Permission denied while restoring the backup."
        except FileNotFoundError:
            return False, "Backup file not found."
        except (sqlite3.Error, OSError) as exc:
            log_error("BACKUP_RESTORE", f"{type(exc).__name__}: {exc}")
            return False, "The backup could not be restored (file may be corrupted)."

        if not init_database(verbose=False):
            return False, "Restore finished but the database could not be verified."
        log_operation("BACKUP_RESTORE", "system", f"restored from {path}")
        note = f" Previous data saved to {safety_copy}." if safety_copy else ""
        return True, f"Database restored successfully.{note}"

    def list_backups(self):
        """Backup files, newest first."""
        try:
            pattern = os.path.join(FILE_PATHS["backup_dir"], f"{BACKUP_PREFIX}*")
            return sorted(glob.glob(pattern), reverse=True)
        except OSError:
            return []

    def start_auto_backup(self, interval=AUTO_BACKUP_INTERVAL_SECONDS):
        """Start a daemon thread that backs up the database periodically."""
        with self._thread_lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop_event.clear()

            def _loop():
                while not self._stop_event.wait(interval):
                    self.backup_database()

            self._thread = threading.Thread(target=_loop, name="auto-backup", daemon=True)
            self._thread.start()
            log_system_event("AUTO_BACKUP", f"started, interval={interval}s")

    def stop_auto_backup(self):
        self._stop_event.set()


backup_service = BackupService()
