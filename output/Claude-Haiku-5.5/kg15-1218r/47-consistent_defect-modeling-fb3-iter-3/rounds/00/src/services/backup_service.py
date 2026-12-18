"""Backup, restore and periodic automatic backup of the SQLite database."""

import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import AUTO_BACKUP_INTERVAL_HOURS, BACKUP_DIR
from services.common import current_operator
from utils.database import db_manager
from utils.logger import log_error, log_operation, log_system_event

BACKUP_PREFIX = "library_backup_"


class BackupService:
    def __init__(self, backup_dir=BACKUP_DIR):
        self.backup_dir = backup_dir
        self._thread = None
        self._stop_event = threading.Event()
        self._guard = threading.Lock()

    def _copy_database(self, source_path, target_path):
        source = sqlite3.connect(source_path)
        try:
            target = sqlite3.connect(target_path)
            try:
                source.backup(target)
            finally:
                target.close()
        finally:
            source.close()

    def create_backup(self):
        """Create a backup file in data/backup. Returns its path or None."""
        try:
            os.makedirs(self.backup_dir, exist_ok=True)
            name = f"{BACKUP_PREFIX}{datetime.now():%Y%m%d_%H%M%S}.db"
            path = os.path.join(self.backup_dir, name)
            self._copy_database(db_manager.db_path, path)
            log_system_event("backup_created", path)
            return path
        except (sqlite3.Error, OSError) as exc:
            log_error("create_backup", str(exc))
            return None

    def list_backups(self):
        pattern = os.path.join(self.backup_dir, f"{BACKUP_PREFIX}*.db")
        return sorted(glob.glob(pattern))

    def restore_backup(self, backup_path):
        """Replace the current database with a backup. A safety backup is made first."""
        try:
            if not os.path.isfile(backup_path):
                log_error("restore_backup", f"Backup file not found: {backup_path}")
                return False
            check = sqlite3.connect(backup_path)
            try:
                integrity = check.execute("PRAGMA integrity_check").fetchone()[0]
            finally:
                check.close()
            if integrity != "ok":
                log_error("restore_backup", f"Backup failed integrity check: {backup_path}")
                return False
            self.create_backup()  # safety snapshot of the current data
            db_manager.close_all()
            self._copy_database(backup_path, db_manager.db_path)
            db_manager.close_all()
            log_operation("restore_backup", current_operator(), f"Restored database from {backup_path}")
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("restore_backup", str(exc))
            return False

    def _auto_loop(self, interval_seconds):
        while not self._stop_event.wait(interval_seconds):
            self.create_backup()

    def start_auto_backup(self, interval_hours=AUTO_BACKUP_INTERVAL_HOURS):
        """Start the periodic backup thread. Returns False if it is already running."""
        with self._guard:
            if self._thread is not None and self._thread.is_alive():
                return False
            self._stop_event.clear()
            interval = max(60.0, float(interval_hours) * 3600.0)
            self._thread = threading.Thread(
                target=self._auto_loop, args=(interval,), name="auto-backup", daemon=True)
            self._thread.start()
            log_system_event("auto_backup_started", f"Interval {interval_hours} hour(s)")
            return True

    def stop_auto_backup(self):
        self._stop_event.set()


backup_service = BackupService()
