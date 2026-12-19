"""Database backup, restore and periodic automatic backup."""
import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_INTERVAL_SECONDS, FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_operation, log_system_event
from utils.validators import clean


class BackupService:
    BACKUP_GLOB = "library_backup_*.db"
    REQUIRED_TABLES = {"user", "book", "user_book"}

    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None
        self._lock = threading.Lock()

    def create_backup(self):
        """Create a backup file in data/backup. Returns its path or None."""
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            target = os.path.join(FILE_PATHS["backup_dir"], f"library_backup_{stamp}.db")
            with db_manager.write_lock:
                source = sqlite3.connect(db_manager.db_path, timeout=10)
                try:
                    destination = sqlite3.connect(target)
                    try:
                        source.backup(destination)
                    finally:
                        destination.close()
                finally:
                    source.close()
        except (sqlite3.Error, OSError) as exc:
            log_error("backup", str(exc))
            return None
        log_system_event("BACKUP_CREATED", target)
        return target

    def list_backups(self):
        """Return backup files, newest first."""
        pattern = os.path.join(FILE_PATHS["backup_dir"], self.BACKUP_GLOB)
        return sorted(glob.glob(pattern), reverse=True)

    def restore_backup(self, backup_path):
        """Restore the database from a backup file. Returns (success, message)."""
        path = clean(backup_path)
        if not path or not os.path.isfile(path):
            return False, "Backup file not found."
        try:
            check = sqlite3.connect(path)
            try:
                tables = {row[0] for row in check.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            finally:
                check.close()
        except sqlite3.Error:
            return False, "The selected file is not a valid SQLite backup."
        if not self.REQUIRED_TABLES <= tables:
            return False, "The selected backup does not contain the library tables."

        safety = self.create_backup()
        if safety is None:
            return False, "Could not create a safety backup, so the restore was cancelled."
        try:
            with db_manager.write_lock:
                source = sqlite3.connect(path)
                try:
                    destination = sqlite3.connect(db_manager.db_path, timeout=10)
                    try:
                        source.backup(destination)
                    finally:
                        destination.close()
                finally:
                    source.close()
        except (sqlite3.Error, OSError) as exc:
            log_error("restore", str(exc))
            return False, f"Restore failed: {exc}. Safety backup saved as {os.path.basename(safety)}."
        log_operation("RESTORE_BACKUP", None, f"source={os.path.basename(path)}")
        return True, (f"Database restored from {os.path.basename(path)}. "
                      f"A safety backup was saved as {os.path.basename(safety)}.")

    def start_periodic_backup(self, interval_seconds=BACKUP_INTERVAL_SECONDS):
        """Start a daemon thread that creates backups at a fixed interval."""
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return False
            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._run_periodic,
                args=(interval_seconds,),
                name="periodic-backup",
                daemon=True,
            )
            self._thread.start()
        log_system_event("PERIODIC_BACKUP_STARTED", f"interval={interval_seconds}s")
        return True

    def _run_periodic(self, interval_seconds):
        while not self._stop_event.wait(interval_seconds):
            self.create_backup()

    def stop_periodic_backup(self):
        self._stop_event.set()


backup_service = BackupService()
