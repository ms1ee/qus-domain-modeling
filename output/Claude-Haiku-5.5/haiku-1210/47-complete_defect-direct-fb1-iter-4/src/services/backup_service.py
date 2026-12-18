"""Database backup, restore and periodic automatic backup."""

import datetime
import glob
import os
import sqlite3
import threading
import time

from config.settings import AUTO_BACKUP_INTERVAL_SECONDS, FILE_PATHS
from services.auth_service import current_actor
from utils.database import DatabaseError, db_manager
from utils.logger import log_error, log_operation

BACKUP_PREFIX = "library_backup_"


class BackupService:
    """Creates library_backup_*.db copies in data/backup and restores them."""

    def __init__(self):
        self._lock = threading.Lock()
        self._timer = None
        self._interval = None

    @staticmethod
    def _copy_database(source_path, target_path):
        source = sqlite3.connect(source_path, timeout=10)
        target = None
        try:
            target = sqlite3.connect(target_path, timeout=10)
            source.backup(target)
        finally:
            if target is not None:
                target.close()
            source.close()

    def backup_database(self):
        """Create a backup now. Returns the backup file path, or None on failure."""
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            target = os.path.join(FILE_PATHS["backup_dir"], f"{BACKUP_PREFIX}{stamp}.db")
            self._copy_database(db_manager.db_path, target)
            log_operation("BACKUP", current_actor(), f"backup created: {target}")
            return target
        except (OSError, sqlite3.Error) as exc:
            log_error("backup", f"{type(exc).__name__}: {exc}")
            return None

    @staticmethod
    def _is_valid_backup(path):
        connection = None
        try:
            connection = sqlite3.connect(path, timeout=5)
            rows = connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name IN ('user', 'book')"
            ).fetchall()
            return len(rows) == 2
        except sqlite3.Error:
            return False
        finally:
            if connection is not None:
                connection.close()

    def restore_database(self, backup_path):
        """Replace the live database with the given backup. Returns (bool, message)."""
        path = (backup_path or "").strip()
        if not path or not os.path.isfile(path):
            return False, "Backup file not found."
        if not self._is_valid_backup(path):
            return False, "The selected file is not a valid library backup."

        safety_copy = self.backup_database()
        try:
            db_manager.close_all()
            parent = os.path.dirname(os.path.abspath(db_manager.db_path))
            os.makedirs(parent, exist_ok=True)
            self._copy_database(path, db_manager.db_path)
            db_manager.init_tables()
        except (OSError, sqlite3.Error, DatabaseError) as exc:
            log_error("restore", f"{type(exc).__name__}: {exc}")
            return False, "Restore failed. Check file permissions and try again."

        log_operation("RESTORE", current_actor(), f"database restored from {path}")
        note = f" A safety backup was saved to {safety_copy}." if safety_copy else ""
        return True, f"Database restored from {os.path.basename(path)}.{note}"

    def list_backups(self):
        """Backup files, newest first."""
        pattern = os.path.join(FILE_PATHS["backup_dir"], f"{BACKUP_PREFIX}*.db")
        try:
            files = glob.glob(pattern)
            return sorted(files, key=os.path.getmtime, reverse=True)
        except OSError as exc:
            log_error("list backups", str(exc))
            return []

    def check_and_run_daily_backup(self):
        """Create a backup at startup when the latest one is older than the interval."""
        backups = self.list_backups()
        if backups:
            try:
                age = time.time() - os.path.getmtime(backups[0])
            except OSError:
                age = AUTO_BACKUP_INTERVAL_SECONDS
            if age < AUTO_BACKUP_INTERVAL_SECONDS:
                return None
        return self.backup_database()

    # -------------------------------------------------- periodic backups
    def start_periodic_backup(self, interval_seconds=None):
        with self._lock:
            if self._timer is not None:
                return False
            self._interval = interval_seconds or AUTO_BACKUP_INTERVAL_SECONDS
            self._schedule_locked()
        log_operation("BACKUP_SCHEDULE", current_actor(),
                      f"periodic backup started every {self._interval} seconds")
        return True

    def stop_periodic_backup(self):
        with self._lock:
            if self._timer is None:
                return False
            self._timer.cancel()
            self._timer = None
            self._interval = None
        log_operation("BACKUP_SCHEDULE", current_actor(), "periodic backup stopped")
        return True

    def is_periodic_running(self):
        return self._timer is not None

    def _schedule_locked(self):
        timer = threading.Timer(self._interval, self._on_timer)
        timer.daemon = True
        self._timer = timer
        timer.start()

    def _on_timer(self):
        self.backup_database()
        with self._lock:
            if self._timer is not None:
                self._schedule_locked()


backup_service = BackupService()
