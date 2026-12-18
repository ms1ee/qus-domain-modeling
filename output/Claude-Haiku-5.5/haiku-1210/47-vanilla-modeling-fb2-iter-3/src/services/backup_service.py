"""Database backup, restore and periodic automatic backup."""
import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_system_event

REQUIRED_TABLES = {"user", "book", "user_book"}


class BackupService:
    def __init__(self) -> None:
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()

    @staticmethod
    def backup_dir() -> str:
        return FILE_PATHS["backup_dir"]

    @staticmethod
    def _copy_database(source_path: str, target_path: str) -> None:
        source = sqlite3.connect(source_path)
        try:
            target = sqlite3.connect(target_path)
            try:
                source.backup(target)
            finally:
                target.close()
        finally:
            source.close()

    def create_backup(self) -> str | None:
        """Create library_backup_*.db in data/backup. Returns the path or None on failure."""
        try:
            os.makedirs(self.backup_dir(), exist_ok=True)
            if not os.path.isfile(db_manager.db_path):
                raise FileNotFoundError(f"Database file not found: {db_manager.db_path}")
            name = f"library_backup_{datetime.now():%Y%m%d_%H%M%S_%f}.db"
            path = os.path.join(self.backup_dir(), name)
            self._copy_database(db_manager.db_path, path)
        except (OSError, sqlite3.Error) as exc:
            log_error("BACKUP", str(exc))
            return None
        log_system_event("BACKUP", f"Backup created: {path}")
        return path

    @staticmethod
    def _is_valid_backup(path: str) -> bool:
        try:
            conn = sqlite3.connect(path)
            try:
                rows = conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
            finally:
                conn.close()
        except sqlite3.Error:
            return False
        names = {row[0] for row in rows}
        return REQUIRED_TABLES.issubset(names)

    def restore_backup(self, backup_path) -> tuple[bool, str]:
        if not backup_path or not os.path.isfile(backup_path):
            return False, "Backup file not found."
        if not self._is_valid_backup(backup_path):
            return False, "The selected file is not a valid library database backup."
        safety = self.create_backup()
        try:
            self._copy_database(backup_path, db_manager.db_path)
        except (OSError, sqlite3.Error) as exc:
            log_error("RESTORE", str(exc))
            return False, f"Restore failed: {exc}"
        log_system_event("RESTORE", f"Database restored from {backup_path}")
        note = f" Previous data was saved to {safety}." if safety else ""
        return True, "Database restored successfully." + note

    def list_backups(self) -> list[str]:
        files = glob.glob(os.path.join(self.backup_dir(), "library_backup_*.db"))
        files += glob.glob(os.path.join(self.backup_dir(), "library_backup_*.sql"))
        return sorted(files)

    def start_periodic_backup(self, interval_seconds: int) -> threading.Thread:
        """Start a daemon thread that creates a backup every interval_seconds."""
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return self._thread
            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._periodic_loop, args=(interval_seconds,),
                name="periodic-backup", daemon=True)
            self._thread.start()
            return self._thread

    def _periodic_loop(self, interval_seconds: int) -> None:
        while not self._stop_event.wait(interval_seconds):
            path = self.create_backup()
            log_system_event("AUTO_BACKUP", path or "automatic backup failed")

    def stop_periodic_backup(self) -> None:
        self._stop_event.set()


backup_service = BackupService()
