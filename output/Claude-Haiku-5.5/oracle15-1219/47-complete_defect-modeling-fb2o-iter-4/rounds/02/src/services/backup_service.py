"""Database backup, restore and periodic automatic backup."""
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import AUTO_BACKUP_INTERVAL_SECONDS, FILE_PATHS
from utils.database import db_manager, init_database
from utils.logger import log_error, log_operation

BACKUP_PREFIX = "library_backup_"


class BackupService:
    """Creates, lists and restores SQLite backups in data/backup."""

    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None
        self._lock = threading.Lock()

    @staticmethod
    def _copy_database(source, destination):
        src = sqlite3.connect(source, timeout=10)
        try:
            dst = sqlite3.connect(destination)
            try:
                src.backup(dst)
            finally:
                dst.close()
        finally:
            src.close()

    def create_backup(self):
        """Create a timestamped backup. Returns the backup path or None on failure."""
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            path = os.path.join(FILE_PATHS["backup_dir"], f"{BACKUP_PREFIX}{stamp}.db")
            self._copy_database(db_manager.db_path, path)
        except (OSError, sqlite3.Error) as exc:
            log_error("backup", repr(exc))
            return None
        log_operation("backup", "system", f"backup created: {path}")
        return path

    def list_backups(self):
        """Return backup file paths, newest first."""
        folder = FILE_PATHS["backup_dir"]
        try:
            names = [
                name for name in os.listdir(folder)
                if name.startswith(BACKUP_PREFIX) and name.endswith(".db")
            ]
        except OSError:
            return []
        return [os.path.join(folder, name) for name in sorted(names, reverse=True)]

    def restore_backup(self, backup_path):
        """Restore the database from a backup file. Returns (bool, message)."""
        if not backup_path or not os.path.isfile(backup_path):
            return False, "Backup file not found."
        safety = self.create_backup()
        try:
            db_manager.close_all()
            self._copy_database(backup_path, db_manager.db_path)
        except (OSError, sqlite3.Error) as exc:
            log_error("restore", repr(exc))
            return False, "The restore failed; the backup file may be invalid or unreadable."
        init_database(verbose=False)
        log_operation("restore", "admin", f"restored from {backup_path}")
        message = f"Database restored from {os.path.basename(backup_path)}."
        if safety:
            message += f" A safety copy was saved to {safety}."
        return True, message

    def start_auto_backup(self, interval_seconds=AUTO_BACKUP_INTERVAL_SECONDS):
        """Start a background thread that creates periodic backups."""
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._loop, args=(interval_seconds,), name="auto-backup", daemon=True
            )
            self._thread.start()

    def _loop(self, interval_seconds):
        while not self._stop_event.wait(interval_seconds):
            self.create_backup()

    def stop_auto_backup(self):
        """Stop the periodic backup thread."""
        self._stop_event.set()


backup_service = BackupService()
