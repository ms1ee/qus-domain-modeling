"""Database backup, recovery and periodic automatic backups."""
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_INTERVAL_HOURS, DB_CONNECT_TIMEOUT, FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_system_event

BACKUP_PREFIX = "library_backup_"
REQUIRED_TABLES = {"user", "book", "user_book"}


class BackupService:
    """Creates and restores SQLite snapshots stored in data/backup."""

    def __init__(self):
        self._timer = None
        self._interval_seconds = None
        self._lock = threading.Lock()

    @staticmethod
    def _copy_database(source_path, target_path):
        source = sqlite3.connect(source_path, timeout=DB_CONNECT_TIMEOUT)
        try:
            dest = sqlite3.connect(target_path)
            try:
                source.backup(dest)
            finally:
                dest.close()
        finally:
            source.close()

    def backup_database(self):
        """Create a snapshot of the live database. Returns the backup path or None."""
        try:
            backup_dir = FILE_PATHS["backup_dir"]
            os.makedirs(backup_dir, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            target = os.path.join(backup_dir, f"{BACKUP_PREFIX}{stamp}.db")
            counter = 1
            while os.path.exists(target):
                target = os.path.join(backup_dir, f"{BACKUP_PREFIX}{stamp}_{counter}.db")
                counter += 1
            self._copy_database(db_manager.db_path, target)
            log_system_event("BACKUP", f"backup created: {target}")
            return target
        except (sqlite3.Error, OSError) as exc:
            log_error("backup", str(exc))
            return None

    @staticmethod
    def _validate_backup(path):
        conn = sqlite3.connect(path)
        try:
            names = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        finally:
            conn.close()
        missing = REQUIRED_TABLES - names
        if missing:
            raise sqlite3.DatabaseError(f"backup is missing tables: {', '.join(sorted(missing))}")

    def restore_database(self, backup_path):
        """Replace the live database with a backup. A safety snapshot is taken first."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("restore", f"backup file not found: {backup_path}")
            return False
        try:
            self._validate_backup(backup_path)
            safety = self.backup_database()
            db_manager.close_all()
            self._copy_database(backup_path, db_manager.db_path)
            log_system_event("RESTORE", f"restored from {backup_path}; previous state saved to {safety}")
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("restore", str(exc))
            return False

    def list_backups(self):
        directory = FILE_PATHS["backup_dir"]
        try:
            names = [n for n in os.listdir(directory)
                     if n.startswith(BACKUP_PREFIX) and n.endswith(".db")]
        except OSError:
            return []
        return sorted(os.path.join(directory, name) for name in names)

    def start_periodic_backup(self, interval_hours=BACKUP_INTERVAL_HOURS):
        """Start automatic backups every ``interval_hours`` hours (daemon timer)."""
        with self._lock:
            self._interval_seconds = max(60, int(interval_hours * 3600))
            self._schedule_locked()
        log_system_event("BACKUP_SCHEDULE", f"periodic backup every {interval_hours} hour(s)")

    def _schedule_locked(self):
        if self._timer is not None:
            self._timer.cancel()
        timer = threading.Timer(self._interval_seconds, self._on_timer)
        timer.daemon = True
        self._timer = timer
        timer.start()

    def _on_timer(self):
        self.backup_database()
        with self._lock:
            if self._interval_seconds is not None:
                self._schedule_locked()

    def stop_periodic_backup(self):
        with self._lock:
            self._interval_seconds = None
            if self._timer is not None:
                self._timer.cancel()
                self._timer = None


backup_service = BackupService()
