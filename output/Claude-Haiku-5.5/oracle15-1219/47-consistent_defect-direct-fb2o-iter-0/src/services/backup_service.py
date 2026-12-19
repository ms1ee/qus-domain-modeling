"""Database backup, restore and periodic automatic backup."""
import os
import sqlite3
import threading
from datetime import datetime
from pathlib import Path

from config.settings import BACKUP_INTERVAL_HOURS, FILE_PATHS
from services.auth_service import auth_service
from utils.database import db_manager
from utils.logger import log_error, log_operation, log_system_event

BACKUP_PREFIX = "library_backup_"
BACKUP_SUFFIX = ".db"
REQUIRED_TABLES = {"user", "book", "user_book"}


class BackupService:
    """Creates and restores SQLite backups in data/backup."""

    def __init__(self):
        self._thread = None
        self._stop_event = threading.Event()

    @staticmethod
    def _copy_database(source_path, target_path):
        source = target = None
        try:
            source = sqlite3.connect(source_path, timeout=10)
            target = sqlite3.connect(target_path, timeout=10)
            source.backup(target)
            return True
        except sqlite3.Error as exc:
            log_error("backup_copy", str(exc))
            return False
        finally:
            for conn in (source, target):
                if conn is not None:
                    conn.close()

    def create_backup(self):
        """Create a timestamped backup file. Returns the path or None."""
        backup_dir = FILE_PATHS["backup_dir"]
        try:
            os.makedirs(backup_dir, exist_ok=True)
        except OSError as exc:
            log_error("create_backup", f"cannot create backup directory: {exc}")
            return None
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        path = os.path.join(backup_dir, f"{BACKUP_PREFIX}{stamp}{BACKUP_SUFFIX}")
        if not self._copy_database(db_manager.db_path, path):
            return None
        log_system_event("backup", f"backup created: {path}")
        return path

    @staticmethod
    def _is_valid_backup(path):
        conn = None
        try:
            uri = f"{Path(path).resolve().as_uri()}?mode=ro"
            conn = sqlite3.connect(uri, uri=True)
            names = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            return REQUIRED_TABLES.issubset(names)
        except sqlite3.Error as exc:
            log_error("validate_backup", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def restore_backup(self, backup_path):
        """Restore the database from a backup file. A safety backup is taken first."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("restore_backup", f"backup file not found: {backup_path}")
            return False
        if not self._is_valid_backup(backup_path):
            log_error("restore_backup", f"not a valid library backup: {backup_path}")
            return False
        if self.create_backup() is None:
            log_error("restore_backup", "safety backup failed; restore aborted")
            return False
        if not self._copy_database(backup_path, db_manager.db_path):
            return False
        log_operation("restore_backup", auth_service.current_actor_id(), f"restored from {backup_path}")
        return True

    def list_backups(self):
        """Backup file paths sorted by name (oldest first)."""
        backup_dir = FILE_PATHS["backup_dir"]
        try:
            names = os.listdir(backup_dir)
        except OSError:
            return []
        files = sorted(n for n in names if n.startswith(BACKUP_PREFIX) and n.endswith(BACKUP_SUFFIX))
        return [os.path.join(backup_dir, name) for name in files]

    def start_periodic_backup(self, interval_hours=BACKUP_INTERVAL_HOURS):
        """Start a daemon thread that creates a backup every interval_hours."""
        if self._thread is not None and self._thread.is_alive():
            return False
        interval_seconds = max(float(interval_hours), 0.01) * 3600
        self._stop_event.clear()

        def _loop():
            while not self._stop_event.wait(interval_seconds):
                self.create_backup()

        self._thread = threading.Thread(target=_loop, name="periodic-backup", daemon=True)
        self._thread.start()
        log_system_event("backup_schedule", f"periodic backup every {interval_hours} hour(s)")
        return True

    def stop_periodic_backup(self):
        self._stop_event.set()


backup_service = BackupService()
