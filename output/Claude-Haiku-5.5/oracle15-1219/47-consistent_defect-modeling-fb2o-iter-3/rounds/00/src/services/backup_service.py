"""Database backup, restore and periodic automatic backup."""
import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_INTERVAL_HOURS, FILE_PATHS, ensure_directories
from utils.database import db_manager
from utils.logger import log_error, log_operation, log_system_event

_BACKUP_GLOB = "library_backup_*.db"


class BackupService:
    """Creates and restores SQLite backups in data/backup."""

    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None

    @staticmethod
    def _copy_database(source_path: str, target_path: str) -> None:
        source = sqlite3.connect(source_path, timeout=10)
        try:
            target = sqlite3.connect(target_path, timeout=10)
            try:
                source.backup(target)
            finally:
                target.close()
        finally:
            source.close()

    def create_backup(self):
        """Create a timestamped backup. Returns the backup path or None on failure."""
        try:
            ensure_directories()
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            path = os.path.join(FILE_PATHS["backup_dir"], f"library_backup_{stamp}.db")
            with db_manager.write_lock:
                self._copy_database(db_manager.db_path, path)
            log_operation("backup_created", "system", path)
            return path
        except (sqlite3.Error, OSError) as exc:
            log_error("create_backup", str(exc))
            return None

    def list_backups(self) -> list:
        """Backup files, newest first."""
        pattern = os.path.join(FILE_PATHS["backup_dir"], _BACKUP_GLOB)
        return sorted(glob.glob(pattern), reverse=True)

    @staticmethod
    def _validate_backup(path: str) -> bool:
        conn = sqlite3.connect(path, timeout=5)
        try:
            integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
            if integrity != "ok":
                return False
            tables = {r[0] for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()}
            return {"user", "book", "user_book"}.issubset(tables)
        finally:
            conn.close()

    def restore_from_backup(self, backup_path) -> bool:
        """Restore the database from a backup file. A safety backup is taken first.

        Returns True on success, False otherwise.
        """
        try:
            if not os.path.isfile(backup_path):
                log_error("restore_backup", f"backup not found: {backup_path}")
                return False
            if not self._validate_backup(backup_path):
                log_error("restore_backup", f"invalid backup file: {backup_path}")
                return False
            safety = self.create_backup()
            with db_manager.write_lock:
                self._copy_database(backup_path, db_manager.db_path)
            log_operation("restore_backup", "system",
                          f"restored from {backup_path}; safety copy={safety}")
            return True
        except (FileNotFoundError, PermissionError, sqlite3.Error, OSError) as exc:
            log_error("restore_backup", str(exc))
            return False

    def start_auto_backup(self, interval_hours: float = BACKUP_INTERVAL_HOURS):
        """Start a daemon thread that creates a backup periodically."""
        if self._thread is not None and self._thread.is_alive():
            return self._thread
        self._stop_event.clear()
        interval = max(60, int(interval_hours * 3600))

        def _loop():
            while not self._stop_event.wait(interval):
                self.create_backup()

        self._thread = threading.Thread(target=_loop, name="auto-backup", daemon=True)
        self._thread.start()
        log_system_event("auto_backup", f"started, interval={interval}s")
        return self._thread

    def stop_auto_backup(self) -> None:
        self._stop_event.set()


backup_service = BackupService()
