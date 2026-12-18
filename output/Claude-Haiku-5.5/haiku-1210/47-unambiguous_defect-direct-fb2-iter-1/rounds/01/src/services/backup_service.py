"""Database backup, restore and periodic automatic backup."""

import datetime
import os
import shutil
import sqlite3
import threading

from config.settings import AUTO_BACKUP_INTERVAL_HOURS, FILE_PATHS
from utils.database import db_manager
from utils.errors import DatabaseError
from utils.logger import log_error, log_operation, log_system_event

SQLITE_HEADER = b"SQLite format 3\x00"
BACKUP_PREFIX = "library_backup_"


class BackupService:
    """Creates, lists and restores SQLite backups in data/backup."""

    def __init__(self, backup_dir=None):
        self.backup_dir = backup_dir or FILE_PATHS["backup_dir"]
        self._timer = None
        self._interval_seconds = None
        self._lock = threading.Lock()

    def backup_database(self):
        """Create a consistent backup file. Returns its path or None."""
        try:
            os.makedirs(self.backup_dir, exist_ok=True)
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            target = os.path.join(self.backup_dir, f"{BACKUP_PREFIX}{stamp}.db")
            source = sqlite3.connect(db_manager.db_path, timeout=10)
            try:
                destination = sqlite3.connect(target)
                try:
                    source.backup(destination)
                finally:
                    destination.close()
            finally:
                source.close()
            log_operation("BACKUP", "system", f"backup saved to {target}")
            return target
        except (OSError, sqlite3.Error) as exc:
            log_error("backup.create", str(exc))
            return None

    def list_backups(self):
        """Return backup file paths, newest first."""
        try:
            if not os.path.isdir(self.backup_dir):
                return []
            names = [n for n in os.listdir(self.backup_dir)
                     if n.startswith(BACKUP_PREFIX) and n.endswith(".db")]
            return [os.path.join(self.backup_dir, n) for n in sorted(names, reverse=True)]
        except OSError as exc:
            log_error("backup.list", str(exc))
            return []

    def restore_database(self, backup_path):
        """Replace the live database with a backup. Returns (bool, message)."""
        if not backup_path:
            return False, "No backup file was specified."
        path = os.path.abspath(backup_path)
        try:
            if not os.path.isfile(path):
                return False, "Backup file not found."
            with open(path, "rb") as handle:
                header = handle.read(len(SQLITE_HEADER))
            if header != SQLITE_HEADER:
                return False, "The selected file is not a valid SQLite backup."
            safety = self.backup_database()
            if safety is None:
                return False, "Could not create a safety backup; restore was aborted."
            db_manager.close_all()
            shutil.copyfile(path, db_manager.db_path)
            db_manager.create_schema()
            log_system_event("RESTORE", f"restored from {path}; safety copy {safety}")
            return True, (f"Database restored from {os.path.basename(path)}. "
                          f"A safety copy was saved to {safety}.")
        except FileNotFoundError:
            return False, "Backup file not found."
        except PermissionError:
            return False, "Permission denied while accessing the backup or database file."
        except (OSError, DatabaseError, sqlite3.Error) as exc:
            log_error("backup.restore", str(exc))
            return False, "Restore failed due to a file or database error. See logs/system.log."

    def start_auto_backup(self, interval_hours=AUTO_BACKUP_INTERVAL_HOURS):
        """Start periodic automatic backups in a background timer."""
        with self._lock:
            self._interval_seconds = max(60.0, float(interval_hours) * 3600.0)
            self._schedule()
        log_system_event("AUTO_BACKUP", f"scheduled every {interval_hours} hour(s)")

    def stop_auto_backup(self):
        with self._lock:
            if self._timer is not None:
                self._timer.cancel()
            self._timer = None
            self._interval_seconds = None

    @property
    def auto_backup_running(self):
        return self._timer is not None

    def _schedule(self):
        if self._timer is not None:
            self._timer.cancel()
        self._timer = threading.Timer(self._interval_seconds, self._on_timer)
        self._timer.daemon = True
        self._timer.start()

    def _on_timer(self):
        try:
            self.backup_database()
        except Exception as exc:  # Background thread must never crash.
            log_error("backup.auto", repr(exc))
        with self._lock:
            if self._interval_seconds is not None:
                self._schedule()


backup_service = BackupService()
