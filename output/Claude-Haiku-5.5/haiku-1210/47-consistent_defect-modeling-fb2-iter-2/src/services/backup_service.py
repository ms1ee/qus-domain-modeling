"""Database backup, restore and periodic automatic backups."""
import datetime as dt
import glob
import os
import sqlite3
import threading

from config.settings import AUTO_BACKUP_INTERVAL_HOURS, FILE_PATHS
from services.common import current_actor_id
from utils.database import DatabaseError, db_manager
from utils.logger import log_error, log_operation, log_system_event

REQUIRED_TABLES = {"user", "book", "user_book"}


class BackupService:
    """Creates and restores SQLite backups in data/backup."""

    def __init__(self):
        self.interval_hours = AUTO_BACKUP_INTERVAL_HOURS
        self._stop_event = threading.Event()
        self._thread = None

    @staticmethod
    def _copy_database(source, target):
        source_conn = sqlite3.connect(source)
        target_conn = None
        try:
            target_conn = sqlite3.connect(target)
            source_conn.backup(target_conn)
        finally:
            if target_conn is not None:
                target_conn.close()
            source_conn.close()

    def create_backup(self):
        """Create a backup file. Returns its path or None on failure."""
        try:
            backup_dir = FILE_PATHS["backup_dir"]
            os.makedirs(backup_dir, exist_ok=True)
            stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            target = os.path.join(backup_dir, f"library_backup_{stamp}.db")
            self._copy_database(db_manager.db_path, target)
            log_system_event("backup_created", f"path={target}")
            return target
        except (sqlite3.Error, OSError) as exc:
            log_error("backup", str(exc))
            return None

    def list_backups(self):
        pattern = os.path.join(FILE_PATHS["backup_dir"], "library_backup_*.db")
        return sorted(glob.glob(pattern), reverse=True)

    def _is_library_backup(self, path):
        conn = None
        try:
            conn = sqlite3.connect(path)
            names = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            return REQUIRED_TABLES.issubset(names)
        except sqlite3.Error:
            return False
        finally:
            if conn is not None:
                conn.close()

    def restore_backup(self, backup_path):
        """Replace the live database with a backup. Returns (bool, message)."""
        path = (backup_path or "").strip()
        if not path or not os.path.isfile(path):
            return False, "Backup file not found."
        if not self._is_library_backup(path):
            return False, "The selected file is not a valid library backup."
        safety = self.create_backup()
        try:
            db_manager.close_all()
            self._copy_database(path, db_manager.db_path)
            db_manager.create_schema()
        except (sqlite3.Error, OSError, DatabaseError) as exc:
            log_error("restore", str(exc))
            return False, "Restore failed. Check file permissions and try again."
        log_operation("restore_backup", current_actor_id(), f"source={path}")
        note = f" A safety copy was saved to {safety}." if safety else " Warning: no safety copy could be created."
        return True, f"Database restored from {os.path.basename(path)}.{note}"

    def start_auto_backup(self, interval_hours=None):
        """Start a daemon thread that creates a backup periodically."""
        if self.is_auto_backup_running():
            return False
        hours = interval_hours or self.interval_hours
        seconds = max(1.0, float(hours) * 3600)
        self._stop_event = threading.Event()

        def _loop(stop_event):
            while not stop_event.wait(seconds):
                self.create_backup()

        self._thread = threading.Thread(
            target=_loop, args=(self._stop_event,), name="auto-backup", daemon=True
        )
        self._thread.start()
        log_system_event("auto_backup_started", f"interval_hours={hours}")
        return True

    def stop_auto_backup(self):
        self._stop_event.set()

    def is_auto_backup_running(self):
        return self._thread is not None and self._thread.is_alive()


backup_service = BackupService()
