"""Database backup, restore and periodic automatic backup."""
import contextlib
import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_INTERVAL_SECONDS, FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_operation, log_system_event

BACKUP_PREFIX = "library_backup_"
REQUIRED_TABLES = {"user", "book", "user_book"}


class BackupService:
    def __init__(self):
        self._timer = None
        self._running = False
        self._interval = BACKUP_INTERVAL_SECONDS
        self._lock = threading.Lock()

    @property
    def backup_dir(self):
        return FILE_PATHS["backup_dir"]

    def _backup_path(self, tag=""):
        os.makedirs(self.backup_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return os.path.join(self.backup_dir, f"{BACKUP_PREFIX}{tag}{stamp}.db")

    def create_backup(self, tag=""):
        """Copy the live database to data/backup. Returns (bool, message)."""
        try:
            path = self._backup_path(tag)
            with contextlib.closing(sqlite3.connect(db_manager.db_path)) as source, \
                    contextlib.closing(sqlite3.connect(path)) as target:
                source.backup(target)
        except (sqlite3.Error, OSError) as exc:
            log_error("BACKUP", str(exc))
            return False, f"Backup failed: {exc}"
        log_operation("BACKUP", "system", path)
        return True, f"Backup created: {path}"

    def list_backups(self):
        pattern = os.path.join(self.backup_dir, f"{BACKUP_PREFIX}*.db")
        return sorted(glob.glob(pattern), reverse=True)

    def restore_backup(self, name_or_path):
        """Restore the database from a backup file. A safety backup is made first."""
        candidate = name_or_path
        if not os.path.isfile(candidate):
            candidate = os.path.join(self.backup_dir, os.path.basename(name_or_path))
        if not os.path.isfile(candidate):
            return False, "Backup file not found."
        try:
            with contextlib.closing(sqlite3.connect(candidate)) as check:
                tables = {row[0] for row in check.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'")}
        except sqlite3.Error as exc:
            return False, f"Invalid backup file: {exc}"
        if not REQUIRED_TABLES.issubset(tables):
            return False, "The file is not a valid library backup (required tables are missing)."
        ok, message = self.create_backup(tag="pre_restore_")
        if not ok:
            return False, "Restore aborted: a safety backup could not be created first."
        try:
            db_manager.close_all()
            with contextlib.closing(sqlite3.connect(candidate)) as source, \
                    contextlib.closing(sqlite3.connect(db_manager.db_path)) as target:
                source.backup(target)
        except (sqlite3.Error, OSError) as exc:
            log_error("RESTORE", str(exc))
            return False, f"Restore failed: {exc}"
        log_operation("RESTORE", "system", candidate)
        return True, f"Database restored from {os.path.basename(candidate)}."

    # ----- periodic automatic backup ---------------------------------------
    def start_periodic_backup(self, interval_seconds=None):
        with self._lock:
            self._stop_locked()
            self._interval = interval_seconds or BACKUP_INTERVAL_SECONDS
            self._running = True
            self._schedule_locked()
        log_system_event("AUTO_BACKUP", f"scheduled every {self._interval} seconds")
        return True

    def stop_periodic_backup(self):
        with self._lock:
            self._stop_locked()

    def _stop_locked(self):
        self._running = False
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None

    def _schedule_locked(self):
        timer = threading.Timer(self._interval, self._on_timer)
        timer.daemon = True
        self._timer = timer
        timer.start()

    def _on_timer(self):
        with self._lock:
            if not self._running:
                return
        ok, message = self.create_backup(tag="auto_")
        log_system_event("AUTO_BACKUP", message)
        with self._lock:
            if self._running:
                self._schedule_locked()


backup_service = BackupService()
