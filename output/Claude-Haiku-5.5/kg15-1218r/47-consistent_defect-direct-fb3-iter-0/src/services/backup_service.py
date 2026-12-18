"""Database backup, restore and periodic automatic backup."""
import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import AUTO_BACKUP_INTERVAL_HOURS, BACKUP_KEEP_COUNT, FILE_PATHS
from services.auth_service import auth_service
from utils.database import DatabaseError, db_manager
from utils.logger import log_error, log_operation, log_system_event


class BackupService:
    """Creates and restores backups stored in data/backup."""

    def __init__(self):
        self.backup_dir = FILE_PATHS["backup_dir"]
        self._lock = threading.Lock()
        self._thread = None
        self._stop_event = None

    def create_backup(self, user=None):
        actor = user or auth_service.actor_id()
        try:
            os.makedirs(self.backup_dir, exist_ok=True)
            name = f"library_backup_{datetime.now():%Y%m%d_%H%M%S_%f}.db"
            path = os.path.join(self.backup_dir, name)
            db_manager.backup_to(path)
            self.cleanup_old_backups()
        except (OSError, DatabaseError, sqlite3.Error) as exc:
            log_error("backup", str(exc))
            return None
        log_operation("backup", actor, f"Created backup {name}")
        return path

    def list_backups(self):
        pattern = os.path.join(self.backup_dir, "library_backup_*.db")
        return sorted(glob.glob(pattern), reverse=True)

    def restore_backup(self, path, user=None):
        actor = user or auth_service.actor_id()
        if not path or not os.path.isfile(path):
            log_error("restore", f"Backup file not found: {path}")
            return False
        try:
            check = sqlite3.connect(path)
            try:
                tables = check.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name='user'").fetchall()
            finally:
                check.close()
            if not tables:
                log_error("restore", f"Not a valid library backup: {path}")
                return False
            self.create_backup(user=actor)  # safety copy before overwriting
            db_manager.restore_from(path)
            db_manager.ensure_schema()
        except (OSError, DatabaseError, sqlite3.Error) as exc:
            log_error("restore", str(exc))
            return False
        log_operation("restore", actor, f"Restored database from {os.path.basename(path)}")
        return True

    def cleanup_old_backups(self, keep=BACKUP_KEEP_COUNT):
        removed = 0
        for old_path in self.list_backups()[keep:]:
            try:
                os.remove(old_path)
                removed += 1
            except OSError as exc:
                log_error("backup_cleanup", str(exc))
        return removed

    def _auto_loop(self, interval_seconds, stop_event):
        while not stop_event.wait(interval_seconds):
            self.create_backup(user="auto-backup")
            log_system_event("auto_backup", "Periodic backup completed")

    def start_auto_backup(self, interval_hours=AUTO_BACKUP_INTERVAL_HOURS):
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return False
            self._stop_event = threading.Event()
            self._thread = threading.Thread(
                target=self._auto_loop,
                args=(interval_hours * 3600, self._stop_event),
                name="auto-backup", daemon=True)
            self._thread.start()
        log_system_event("auto_backup", f"Automatic backup scheduled every {interval_hours} hour(s)")
        return True

    def stop_auto_backup(self):
        with self._lock:
            if self._stop_event is not None:
                self._stop_event.set()


backup_service = BackupService()
