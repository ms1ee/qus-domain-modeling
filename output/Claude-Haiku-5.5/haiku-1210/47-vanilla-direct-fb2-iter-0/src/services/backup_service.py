"""Data backup and recovery with periodic automatic backups (data/backup)."""
import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_INTERVAL_HOURS, DB_TIMEOUT_SECONDS, FILE_PATHS
from utils.database import db_manager, init_database
from utils.logger import log_error, log_system_event

BACKUP_PREFIX = "library_backup_"


class BackupService:
    def __init__(self):
        self._timer = None
        self._interval_seconds = None
        self._lock = threading.Lock()

    @staticmethod
    def _copy_database(source_path, target_path):
        source = sqlite3.connect(source_path, timeout=DB_TIMEOUT_SECONDS)
        try:
            target = sqlite3.connect(target_path, timeout=DB_TIMEOUT_SECONDS)
            try:
                source.backup(target)
            finally:
                target.close()
        finally:
            source.close()

    def backup_database(self):
        """Create a timestamped backup in data/backup. Returns the file path or None."""
        try:
            if not os.path.exists(db_manager.db_path):
                log_error("backup", f"database file not found: {db_manager.db_path}")
                return None
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            target = os.path.join(FILE_PATHS["backup_dir"], f"{BACKUP_PREFIX}{stamp}.db")
            self._copy_database(db_manager.db_path, target)
            log_system_event("backup created", target)
            return target
        except (OSError, sqlite3.Error) as exc:
            log_error("backup", str(exc))
            return None

    @staticmethod
    def _validate_backup(path):
        conn = sqlite3.connect(path, timeout=DB_TIMEOUT_SECONDS)
        try:
            row = conn.execute("PRAGMA quick_check").fetchone()
        finally:
            conn.close()
        if not row or row[0] != "ok":
            raise sqlite3.DatabaseError("the backup file failed the integrity check")

    def restore_database(self, backup_path):
        """Restore the database from a backup file. A safety backup of the current data is made first."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("restore", f"backup file not found: {backup_path}")
            return False
        try:
            self._validate_backup(backup_path)
            self.backup_database()
            self._copy_database(backup_path, db_manager.db_path)
            init_database(verbose=False)
            log_system_event("restore", f"database restored from {backup_path}")
            return True
        except (OSError, sqlite3.Error) as exc:
            log_error("restore", str(exc))
            return False

    def list_backups(self):
        """Return backup file paths sorted from newest to oldest."""
        pattern = os.path.join(FILE_PATHS["backup_dir"], f"{BACKUP_PREFIX}*.db")
        try:
            return sorted(glob.glob(pattern), reverse=True)
        except OSError as exc:
            log_error("list backups", str(exc))
            return []

    def start_periodic_backup(self, interval_hours=BACKUP_INTERVAL_HOURS):
        with self._lock:
            self._interval_seconds = max(1, interval_hours) * 3600
            self._schedule_locked()

    def _schedule_locked(self):
        if self._timer is not None:
            self._timer.cancel()
        self._timer = threading.Timer(self._interval_seconds, self._on_timer)
        self._timer.daemon = True
        self._timer.start()

    def _on_timer(self):
        try:
            self.backup_database()
        finally:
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
