"""Database backup, recovery and periodic backup scheduling."""
import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import FILE_PATHS, LIBRARY_SETTINGS
from utils.database import db_manager
from utils.logger import log_error, log_system_event


class BackupService:
    """Creates and restores SQLite backup files (library_backup_*.db)."""

    BACKUP_PREFIX = "library_backup_"

    def __init__(self):
        self.backup_dir = FILE_PATHS["backup_dir"]

    @staticmethod
    def _copy_database(src_path, dst_path):
        src = sqlite3.connect(src_path, timeout=10)
        try:
            dst = sqlite3.connect(dst_path, timeout=10)
            try:
                src.backup(dst)
            finally:
                dst.close()
        finally:
            src.close()

    @staticmethod
    def _is_valid_library_db(path):
        try:
            conn = sqlite3.connect(path, timeout=5)
            try:
                row = conn.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'user'"
                ).fetchone()
            finally:
                conn.close()
            return row is not None
        except sqlite3.Error:
            return False

    def backup_database(self):
        """Create a backup now. Returns the backup file path or None."""
        try:
            os.makedirs(self.backup_dir, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            dest = os.path.join(self.backup_dir, f"{self.BACKUP_PREFIX}{stamp}.db")
            self._copy_database(db_manager.db_path, dest)
            log_system_event("BACKUP", f"created {dest}")
            return dest
        except (OSError, sqlite3.Error) as exc:
            log_error("backup_database", str(exc))
            return None

    def restore_database(self, backup_path):
        """Restore the database from a backup file. Returns (bool, str)."""
        path = (backup_path or "").strip().strip('"')
        try:
            if not os.path.isfile(path):
                raise FileNotFoundError(f"Backup file not found: {path}")
            if not self._is_valid_library_db(path):
                return False, "The selected file is not a valid library backup (no 'user' table)."
            safety = self.backup_database()
            db_manager.close_all()
            self._copy_database(path, db_manager.db_path)
            db_manager.close_all()
            log_system_event("RESTORE", f"restored from {path}")
            message = "Data restored successfully."
            if safety:
                message += f" The previous data was saved to {safety}."
            return True, message
        except FileNotFoundError as exc:
            return False, str(exc)
        except PermissionError:
            return False, "Permission denied while accessing the backup file."
        except (OSError, sqlite3.Error) as exc:
            log_error("restore_database", str(exc))
            return False, "Restore failed due to a file or database error. Data was not changed."

    def list_backups(self):
        """Backup files, newest first."""
        try:
            pattern = os.path.join(self.backup_dir, f"{self.BACKUP_PREFIX}*.db")
            return sorted(glob.glob(pattern), reverse=True)
        except OSError as exc:
            log_error("list_backups", str(exc))
            return []


class BackupScheduler:
    """Runs periodic automatic backups in a daemon thread."""

    def __init__(self, interval_hours):
        self.interval_seconds = max(1, float(interval_hours)) * 3600
        self._stop_event = threading.Event()
        self._thread = None

    def start(self):
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, name="backup-scheduler", daemon=True)
        self._thread.start()

    def _run(self):
        while not self._stop_event.wait(self.interval_seconds):
            backup_service.backup_database()

    def stop(self):
        self._stop_event.set()


backup_service = BackupService()
backup_scheduler = BackupScheduler(LIBRARY_SETTINGS["backup_interval_hours"])
