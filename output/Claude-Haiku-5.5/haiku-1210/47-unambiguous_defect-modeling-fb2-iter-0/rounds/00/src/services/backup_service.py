"""Data backup, recovery and periodic automatic backups."""
import sqlite3
import threading
from datetime import datetime
from pathlib import Path

from config.settings import AUTO_BACKUP_INTERVAL_SECONDS, BACKUP_DIR, DB_TIMEOUT_SECONDS
from utils.database import db_manager
from utils.logger import log_error, log_system_event

REQUIRED_TABLES = {"user", "book", "user_book"}


class BackupService:
    """Creates and restores SQLite backups stored in data/backup."""

    def __init__(self, backup_dir=None):
        self.backup_dir = Path(backup_dir or BACKUP_DIR)
        self.interval = AUTO_BACKUP_INTERVAL_SECONDS
        self._stop_event = threading.Event()
        self._thread = None

    def create_backup(self):
        """Copy the live database to a timestamped backup file. Returns the path or None."""
        try:
            self.backup_dir.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            target = self.backup_dir / f"library_backup_{stamp}.db"
            source = sqlite3.connect(db_manager.db_path, timeout=DB_TIMEOUT_SECONDS)
            destination = sqlite3.connect(str(target))
            try:
                source.backup(destination)
            finally:
                destination.close()
                source.close()
            log_system_event("BACKUP", f"created {target}")
            return str(target)
        except (OSError, sqlite3.Error) as exc:
            log_error("backup", str(exc))
            return None

    def list_backups(self) -> list:
        try:
            return sorted(str(p) for p in self.backup_dir.glob("library_backup_*.db"))
        except OSError as exc:
            log_error("backup_list", str(exc))
            return []

    def restore_backup(self, backup_path):
        """Restore the live database from a backup file. Returns (bool, message)."""
        path = Path(backup_path)
        if not path.is_file():
            log_error("restore", f"backup file not found: {path}")
            return False, "Backup file was not found."
        try:
            check = sqlite3.connect(str(path))
            try:
                names = {row[0] for row in check.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()}
            finally:
                check.close()
            if not REQUIRED_TABLES <= names:
                return False, "The selected file is not a valid library backup."
            safety = self.create_backup()
            source = sqlite3.connect(str(path))
            destination = sqlite3.connect(db_manager.db_path, timeout=DB_TIMEOUT_SECONDS)
            try:
                source.backup(destination)
            finally:
                destination.close()
                source.close()
        except (OSError, sqlite3.Error) as exc:
            log_error("restore", str(exc))
            return False, "The backup could not be restored. The current data was left unchanged."
        log_system_event("RESTORE", f"restored from {path}; safety copy={safety}")
        return True, f"Data restored from {path.name}. A safety copy was saved before restoring."

    # ----- automatic backups ------------------------------------------------
    def start_auto_backup(self, interval=None) -> bool:
        if self._thread is not None and self._thread.is_alive():
            return False
        if interval:
            self.interval = interval
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._auto_loop, name="auto-backup", daemon=True)
        self._thread.start()
        log_system_event("AUTO_BACKUP", f"started, interval={self.interval}s")
        return True

    def _auto_loop(self):
        while not self._stop_event.wait(self.interval):
            self.create_backup()

    def stop_auto_backup(self) -> None:
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=2)
        self._thread = None

    def is_auto_backup_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()


backup_service = BackupService()
