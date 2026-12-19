"""Data backup, restore and periodic automatic backups."""
import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_INTERVAL_HOURS, FILE_PATHS
from services.auth_service import auth_service
from utils.database import db_manager
from utils.logger import log_error, log_operation, log_system_event


class BackupService:
    """Creates and restores SQLite backups stored in data/backup."""

    def __init__(self):
        self._thread = None
        self._stop_event = threading.Event()

    def _backup_dir(self):
        os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
        return FILE_PATHS["backup_dir"]

    def create_backup(self):
        """Create a backup file. Returns the backup path, or None on failure."""
        try:
            name = f"library_backup_{datetime.now():%Y%m%d_%H%M%S_%f}.db"
            path = os.path.join(self._backup_dir(), name)
            source = sqlite3.connect(db_manager.db_path)
            try:
                target = sqlite3.connect(path)
                try:
                    source.backup(target)
                finally:
                    target.close()
            finally:
                source.close()
        except (sqlite3.Error, OSError) as exc:
            log_error("BACKUP", f"{type(exc).__name__}: {exc}")
            return None
        log_system_event("BACKUP", f"Backup created: {path}")
        return path

    def list_backups(self):
        try:
            files = glob.glob(os.path.join(FILE_PATHS["backup_dir"], "library_backup_*.db"))
        except OSError:
            return []
        return sorted(files, reverse=True)

    def restore_backup(self, backup_path):
        """Restore the database from a backup file. Returns True on success, False otherwise."""
        if not backup_path or not os.path.isfile(backup_path):
            return False
        try:
            check = sqlite3.connect(backup_path)
            try:
                tables = {row[0] for row in check.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            finally:
                check.close()
            if "user" not in tables or "book" not in tables:
                log_error("RESTORE", f"Invalid backup file: {backup_path}")
                return False
            self.create_backup()
            db_manager.close_all()
            source = sqlite3.connect(backup_path)
            try:
                target = sqlite3.connect(db_manager.db_path)
                try:
                    source.backup(target)
                finally:
                    target.close()
            finally:
                source.close()
        except (sqlite3.Error, OSError) as exc:
            log_error("RESTORE", f"{type(exc).__name__}: {exc}")
            return False
        actor = auth_service.current_user["StudentId"] if auth_service.current_user else "system"
        log_operation("RESTORE", actor, f"Database restored from {backup_path}")
        return True

    def start_periodic_backup(self, interval_hours=BACKUP_INTERVAL_HOURS):
        """Start a daemon thread that creates a backup every interval_hours."""
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        interval = max(1.0, float(interval_hours) * 3600)

        def _loop():
            while not self._stop_event.wait(interval):
                self.create_backup()

        self._thread = threading.Thread(target=_loop, name="periodic-backup", daemon=True)
        self._thread.start()

    def stop_periodic_backup(self):
        self._stop_event.set()


backup_service = BackupService()
