"""Database backup, recovery and periodic automatic backups."""
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_INTERVAL_SECONDS, FILE_PATHS
from utils.database import db_manager, ensure_schema
from utils.logger import log_error, log_system_event

BACKUP_PREFIX = "library_backup_"
BACKUP_EXTENSION = ".db"


class BackupService:
    """Creates and restores SQLite backups using the SQLite backup API."""

    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None
        self._lock = threading.Lock()

    @staticmethod
    def _copy_database(source_path, target_path):
        source = sqlite3.connect(source_path)
        try:
            target = sqlite3.connect(target_path)
            try:
                source.backup(target)
            finally:
                target.close()
        finally:
            source.close()

    def backup_database(self):
        """Create a timestamped backup in data/backup. Returns the file path or None."""
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            target = os.path.join(FILE_PATHS["backup_dir"], f"{BACKUP_PREFIX}{stamp}{BACKUP_EXTENSION}")
            self._copy_database(db_manager.db_path, target)
            log_system_event("backup_created", target)
            return target
        except (sqlite3.Error, OSError) as exc:
            log_error("backup", str(exc))
            return None

    def restore_database(self, backup_path):
        """Replace the active database with a backup. A safety backup is made first."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("restore", f"backup file not found: {backup_path}")
            return False
        try:
            safety = self.backup_database()
            db_manager.close_all()
            self._copy_database(backup_path, db_manager.db_path)
            restored = ensure_schema()
            log_system_event("restore", f"source={backup_path}; safety_backup={safety}; ok={restored}")
            return restored
        except (sqlite3.Error, OSError) as exc:
            log_error("restore", str(exc))
            return False

    def list_backups(self):
        try:
            names = os.listdir(FILE_PATHS["backup_dir"])
        except OSError:
            return []
        matches = [
            os.path.join(FILE_PATHS["backup_dir"], name)
            for name in names
            if name.startswith(BACKUP_PREFIX) and name.endswith(BACKUP_EXTENSION)
        ]
        return sorted(matches)

    def start_periodic_backup(self, interval_seconds=BACKUP_INTERVAL_SECONDS):
        """Start a daemon thread that backs up the database periodically."""
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return self._thread
            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._run_periodic,
                args=(interval_seconds,),
                name="periodic-backup",
                daemon=True,
            )
            self._thread.start()
            log_system_event("periodic_backup_started", f"interval_seconds={interval_seconds}")
            return self._thread

    def _run_periodic(self, interval_seconds):
        while not self._stop_event.wait(interval_seconds):
            self.backup_database()

    def stop_periodic_backup(self):
        self._stop_event.set()


backup_service = BackupService()
