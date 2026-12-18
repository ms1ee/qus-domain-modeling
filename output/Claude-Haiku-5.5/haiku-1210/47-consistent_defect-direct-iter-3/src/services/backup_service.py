"""Database backup, restore and periodic automatic backup."""
import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_INTERVAL_HOURS, BACKUP_KEEP, FILE_PATHS
from services.auth_service import auth_service
from utils.database import db_manager
from utils.logger import log_error, log_operation, log_system_event

BACKUP_PATTERN = "library_backup_*.db"
REQUIRED_TABLES = {"user", "book", "user_book"}


class BackupService:
    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None
        self._lock = threading.Lock()

    @staticmethod
    def _backup_dir():
        os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
        return FILE_PATHS["backup_dir"]

    def create_backup(self):
        """Copy the live database into data/backup. Returns the backup path or None."""
        try:
            target = os.path.join(
                self._backup_dir(), f"library_backup_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}.db"
            )
            source = sqlite3.connect(db_manager.db_path, timeout=10)
            try:
                dest = sqlite3.connect(target)
                try:
                    source.backup(dest)
                finally:
                    dest.close()
            finally:
                source.close()
            log_system_event("BACKUP", f"backup created: {target}")
            return target
        except (OSError, sqlite3.Error) as exc:
            log_error("BACKUP", str(exc))
            return None

    def list_backups(self):
        try:
            return sorted(glob.glob(os.path.join(self._backup_dir(), BACKUP_PATTERN)))
        except OSError as exc:
            log_error("BACKUP_LIST", str(exc))
            return []

    def prune_backups(self, keep=BACKUP_KEEP):
        removed = 0
        files = self.list_backups()
        for old in files[:-keep] if keep > 0 else files:
            try:
                os.remove(old)
                removed += 1
            except OSError as exc:
                log_error("BACKUP_PRUNE", str(exc))
        return removed

    def restore_backup(self, backup_path):
        """Replace the live database with a backup file after validating it. Returns True on success."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("RESTORE", f"backup file not found: {backup_path}")
            return False
        try:
            check = sqlite3.connect(backup_path)
            try:
                tables = {row[0] for row in check.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            finally:
                check.close()
            if not REQUIRED_TABLES <= tables:
                log_error("RESTORE", f"backup lacks required tables: {backup_path}")
                return False
            self.create_backup()  # safety copy of the current data
            db_manager.close_all()
            source = sqlite3.connect(backup_path)
            dest = sqlite3.connect(db_manager.db_path)
            try:
                source.backup(dest)
            finally:
                dest.close()
                source.close()
            db_manager.initialize_schema()
            log_operation("DB_RESTORE", auth_service.actor_id(), f"restored from {backup_path}")
            return True
        except (OSError, sqlite3.Error) as exc:
            log_error("RESTORE", str(exc))
            return False

    def _loop(self, seconds, keep):
        while not self._stop_event.wait(seconds):
            self.create_backup()
            self.prune_backups(keep)

    def start_periodic_backup(self, interval_hours=BACKUP_INTERVAL_HOURS, keep=BACKUP_KEEP):
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._loop, args=(interval_hours * 3600, keep), name="periodic-backup", daemon=True
            )
            self._thread.start()

    def stop_periodic_backup(self):
        self._stop_event.set()


backup_service = BackupService()
