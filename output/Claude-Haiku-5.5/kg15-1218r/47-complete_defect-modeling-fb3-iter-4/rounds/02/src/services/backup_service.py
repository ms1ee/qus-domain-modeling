"""Database backup, restore and periodic automatic backup."""

import os
import sqlite3
import threading
from datetime import datetime

from config import settings
from utils.database import db_manager, init_database
from utils.logger import log_error, log_operation, log_system_event

BACKUP_PREFIX = "library_backup_"
BACKUP_SUFFIX = ".db"


class BackupService:
    """Creates and restores SQLite backups in data/backup."""

    def __init__(self):
        self._timer = None
        self._lock = threading.Lock()
        self._running = False
        self.interval_hours = settings.BACKUP_INTERVAL_HOURS

    def _copy_database(self, source_path, target_path):
        source = sqlite3.connect(source_path, timeout=settings.DB_TIMEOUT)
        try:
            target = sqlite3.connect(target_path)
            try:
                source.backup(target)
            finally:
                target.close()
        finally:
            source.close()

    def create_backup(self):
        """Create a backup file and return its path, or None on failure."""
        try:
            os.makedirs(settings.BACKUP_DIR, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            dest_path = os.path.join(settings.BACKUP_DIR, f"{BACKUP_PREFIX}{stamp}{BACKUP_SUFFIX}")
            self._copy_database(db_manager.db_path, dest_path)
        except (OSError, sqlite3.Error) as exc:
            log_error("backup", str(exc))
            return None
        log_operation("backup", None, f"backup created at {dest_path}")
        return dest_path

    def list_backups(self):
        try:
            names = os.listdir(settings.BACKUP_DIR)
        except OSError:
            return []
        files = [
            os.path.join(settings.BACKUP_DIR, name)
            for name in names
            if name.startswith(BACKUP_PREFIX) and name.endswith(BACKUP_SUFFIX)
        ]
        return sorted(files, reverse=True)

    def restore_backup(self, backup_path):
        """Restore the database from a backup file. Returns (bool, message)."""
        if not backup_path or not os.path.isfile(backup_path):
            return False, "Backup file not found."
        try:
            probe = sqlite3.connect(backup_path)
            try:
                probe.execute("SELECT COUNT(*) FROM sqlite_master").fetchone()
            finally:
                probe.close()
        except sqlite3.Error:
            return False, "The selected file is not a valid SQLite backup."

        safety = self.create_backup()
        if safety is None:
            return False, "Could not create a safety backup before restoring. Restore cancelled."
        try:
            self._copy_database(backup_path, db_manager.db_path)
        except (OSError, sqlite3.Error) as exc:
            log_error("restore", str(exc))
            return False, "Restore failed. See logs/system.log for details."
        init_database(verbose=False)
        log_system_event("restore", f"database restored from {backup_path}")
        return True, (
            f"Database restored from {os.path.basename(backup_path)}. "
            f"A safety copy was saved as {os.path.basename(safety)}."
        )

    def start_periodic_backup(self, interval_hours=None):
        with self._lock:
            if self._running:
                return
            self._running = True
            if interval_hours:
                self.interval_hours = interval_hours
            self._schedule()
        log_system_event("backup", f"periodic backup scheduled every {self.interval_hours} hour(s)")

    def _schedule(self):
        self._timer = threading.Timer(self.interval_hours * 3600, self._on_timer)
        self._timer.daemon = True
        self._timer.start()

    def _on_timer(self):
        self.create_backup()
        with self._lock:
            if self._running:
                self._schedule()

    def stop_periodic_backup(self):
        with self._lock:
            self._running = False
            if self._timer is not None:
                self._timer.cancel()
                self._timer = None


backup_service = BackupService()
