"""Database backup, restore and periodic automatic backup."""
import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_INTERVAL_HOURS, FILE_PATHS
from utils.database import DatabaseError, db_manager
from utils.logger import log_error, log_operation, log_system_event

BACKUP_PREFIX = "library_backup_"


class BackupService:
    """Creates and restores SQLite backups in data/backup."""

    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None

    @staticmethod
    def _copy(source_path, target_path):
        source = sqlite3.connect(source_path, timeout=10)
        try:
            target = sqlite3.connect(target_path, timeout=10)
            try:
                source.backup(target)
            finally:
                target.close()
        finally:
            source.close()

    def backup_database(self):
        """Create a timestamped backup. Returns the backup path, or None on failure."""
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            destination = os.path.join(FILE_PATHS["backup_dir"], f"{BACKUP_PREFIX}{stamp}.db")
            self._copy(db_manager.db_path, destination)
        except (OSError, sqlite3.Error) as exc:
            log_error("BACKUP", str(exc))
            return None
        log_system_event("BACKUP", f"database backed up to {destination}")
        return destination

    def restore_database(self, backup_path):
        """Restore the live database from a backup file. Returns (bool, message)."""
        try:
            if not backup_path or not os.path.isfile(backup_path):
                raise FileNotFoundError(backup_path)
            safety_copy = self.backup_database()
            db_manager.close_all()
            self._copy(backup_path, db_manager.db_path)
            db_manager.init_tables()
        except FileNotFoundError:
            log_error("RESTORE", f"backup not found: {backup_path}")
            return False, "Backup file not found."
        except PermissionError:
            log_error("RESTORE", f"permission denied: {backup_path}")
            return False, "Permission denied while restoring the database."
        except (OSError, sqlite3.Error, DatabaseError) as exc:
            log_error("RESTORE", str(exc))
            return False, "Restore failed. The database may be unchanged."
        log_operation("RESTORE", "system", f"restored from {backup_path}")
        note = f" Safety copy saved to {safety_copy}." if safety_copy else ""
        return True, f"Database restored from {backup_path}.{note}"

    def list_backups(self):
        """Return backup file paths, newest first."""
        pattern = os.path.join(FILE_PATHS["backup_dir"], f"{BACKUP_PREFIX}*.db")
        try:
            return sorted(glob.glob(pattern), reverse=True)
        except OSError:
            return []

    def start_periodic_backup(self, interval_hours=BACKUP_INTERVAL_HOURS):
        """Start a daemon thread that backs up the database periodically."""
        if self._thread is not None and self._thread.is_alive():
            return self._thread
        interval_seconds = max(1.0, float(interval_hours) * 3600)
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._loop, args=(interval_seconds,), name="periodic-backup", daemon=True
        )
        self._thread.start()
        log_system_event("BACKUP_SCHEDULE", f"periodic backup every {interval_hours} hour(s)")
        return self._thread

    def _loop(self, interval_seconds):
        while not self._stop_event.wait(interval_seconds):
            try:
                self.backup_database()
            except Exception as exc:  # the scheduler must survive any failure
                log_error("BACKUP_SCHEDULE", repr(exc))

    def stop_periodic_backup(self):
        self._stop_event.set()


backup_service = BackupService()
