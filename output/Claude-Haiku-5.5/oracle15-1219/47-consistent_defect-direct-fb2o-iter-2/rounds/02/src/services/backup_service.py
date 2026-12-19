"""Data backup and recovery, including periodic automatic backups (data/backup)."""

import datetime
import os
import threading

from config.settings import BACKUP_INTERVAL_SECONDS, FILE_PATHS
from utils.database import DatabaseError, db_manager, ensure_schema
from utils.logger import get_actor, log_error, log_operation, log_system_event

BACKUP_PREFIX = "library_backup_"
BACKUP_SUFFIX = ".db"


class BackupService:
    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None
        self._interval = BACKUP_INTERVAL_SECONDS

    def backup_database(self):
        """Create a timestamped backup file. Returns its path, or None on failure."""
        directory = FILE_PATHS["backup_dir"]
        try:
            os.makedirs(directory, exist_ok=True)
            name = f"{BACKUP_PREFIX}{datetime.datetime.now():%Y%m%d_%H%M%S}{BACKUP_SUFFIX}"
            path = os.path.join(directory, name)
            db_manager.backup_to(path)
        except (OSError, DatabaseError) as exc:
            log_error("backup", str(exc))
            return None
        log_system_event("backup", f"Backup created: {path}")
        return path

    def restore_database(self, backup_path):
        """Replace the live database with a backup. A safety copy is made first."""
        if not backup_path or not os.path.isfile(backup_path) or not backup_path.lower().endswith(BACKUP_SUFFIX):
            log_error("restore", f"Invalid backup file: {backup_path}")
            return False
        safety_copy = self.backup_database()
        try:
            db_manager.restore_from(backup_path)
            ensure_schema()
        except (OSError, DatabaseError) as exc:
            log_error("restore", str(exc))
            return False
        log_operation("restore_backup", get_actor(), f"source={backup_path}, safety_copy={safety_copy}")
        return True

    def list_backups(self):
        """Backup files sorted newest first."""
        directory = FILE_PATHS["backup_dir"]
        try:
            names = [
                name
                for name in os.listdir(directory)
                if name.startswith(BACKUP_PREFIX) and name.endswith(BACKUP_SUFFIX)
            ]
        except OSError:
            return []
        return [os.path.join(directory, name) for name in sorted(names, reverse=True)]

    def start_periodic_backup(self, interval_seconds=None):
        if self._thread is not None and self._thread.is_alive():
            return
        if interval_seconds:
            self._interval = interval_seconds
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, name="auto-backup", daemon=True)
        self._thread.start()
        log_system_event("auto_backup", f"Periodic backup started, interval={self._interval}s")

    def _run_loop(self):
        while not self._stop_event.wait(self._interval):
            self.backup_database()

    def stop_periodic_backup(self):
        self._stop_event.set()


backup_service = BackupService()
