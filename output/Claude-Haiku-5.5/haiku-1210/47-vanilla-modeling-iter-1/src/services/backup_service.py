"""Data backup, recovery and periodic automatic backup."""
import contextlib
import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_DIR, BACKUP_INTERVAL_SECONDS, ensure_directories
from services.auth_service import auth_service
from utils.database import db_manager, init_database
from utils.logger import log_error, log_operation, log_system_event

REQUIRED_TABLES = {"user", "book", "user_book"}


class BackupService:
    def __init__(self):
        self._timer = None
        self._interval = None
        self._lock = threading.Lock()

    @staticmethod
    def _copy_database(src_path, dst_path):
        with contextlib.closing(sqlite3.connect(src_path)) as src:
            with contextlib.closing(sqlite3.connect(dst_path)) as dst:
                src.backup(dst)

    def create_backup(self):
        """Create library_backup_<timestamp>.db in data/backup. Returns (success, path_or_message)."""
        ensure_directories()
        if not os.path.exists(db_manager.db_path):
            return False, "Database file not found; nothing to back up."
        path = os.path.join(BACKUP_DIR, f"library_backup_{datetime.now():%Y%m%d_%H%M%S}.db")
        try:
            self._copy_database(db_manager.db_path, path)
        except (sqlite3.Error, OSError) as exc:
            log_error("create_backup", str(exc))
            return False, f"Backup failed: {exc}"
        log_operation("backup", auth_service.actor_id(), f"backup created: {path}")
        return True, path

    def list_backups(self):
        """Sorted list (oldest first) of backup file paths."""
        try:
            return sorted(glob.glob(os.path.join(BACKUP_DIR, "library_backup_*.db")))
        except OSError as exc:
            log_error("list_backups", str(exc))
            return []

    def restore_backup(self, backup_path):
        """Replace the current database with a backup. Returns (success, message)."""
        if not backup_path or not os.path.isfile(backup_path):
            return False, "Backup file not found."
        try:
            with contextlib.closing(sqlite3.connect(backup_path)) as check:
                tables = {row[0] for row in check.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if not REQUIRED_TABLES <= tables:
                return False, "Invalid backup file: required tables are missing."
            self.create_backup()  # safety snapshot of the current data
            db_manager.close_all()
            self._copy_database(backup_path, db_manager.db_path)
            init_database()
        except (sqlite3.Error, OSError) as exc:
            log_error("restore_backup", str(exc))
            return False, f"Restore failed: {exc}"
        auth_service.logout()
        log_system_event("restore", f"database restored from {backup_path}")
        return True, "Database restored successfully. Please log in again."

    def start_periodic_backup(self, interval_seconds=BACKUP_INTERVAL_SECONDS):
        with self._lock:
            self._interval = interval_seconds
            self._schedule_locked()
        log_system_event("periodic_backup", f"started, interval={interval_seconds}s")
        return True

    def stop_periodic_backup(self):
        with self._lock:
            self._interval = None
            if self._timer is not None:
                self._timer.cancel()
                self._timer = None
        return True

    def _schedule_locked(self):
        if self._timer is not None:
            self._timer.cancel()
        self._timer = threading.Timer(self._interval, self._on_timer)
        self._timer.daemon = True
        self._timer.start()

    def _on_timer(self):
        try:
            self.create_backup()
        except Exception as exc:  # noqa: BLE001 - background thread must survive errors
            log_error("periodic_backup", repr(exc))
        with self._lock:
            if self._interval:
                self._schedule_locked()


backup_service = BackupService()
