"""Database backup, restore and periodic automatic backup."""
import glob
import os
import sqlite3
import threading
from datetime import datetime
from typing import Optional

from config.settings import AUTO_BACKUP_INTERVAL_SECONDS, FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_system_event

REQUIRED_TABLES = {"user", "book", "user_book"}


class BackupManager:
    """Creates and restores SQLite backups under data/backup."""

    def __init__(self) -> None:
        self.interval = AUTO_BACKUP_INTERVAL_SECONDS
        self.running = False
        self._timer: Optional[threading.Timer] = None
        self._lock = threading.RLock()

    def create_backup(self) -> Optional[str]:
        """Copy the live database into data/backup. Returns the backup path or None."""
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            name = f"library_backup_{datetime.now():%Y%m%d_%H%M%S}.db"
            path = os.path.join(FILE_PATHS["backup_dir"], name)
            source = sqlite3.connect(db_manager.db_path)
            try:
                target = sqlite3.connect(path)
                try:
                    source.backup(target)
                finally:
                    target.close()
            finally:
                source.close()
            log_system_event("BACKUP", f"created {path}")
            return path
        except (OSError, sqlite3.Error) as exc:
            log_error("BACKUP", str(exc))
            return None

    @staticmethod
    def _is_valid_backup(path: str) -> bool:
        try:
            conn = sqlite3.connect(path)
            try:
                tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            finally:
                conn.close()
            return REQUIRED_TABLES.issubset(tables)
        except sqlite3.Error:
            return False

    def restore_backup(self, backup_path: str) -> bool:
        """Restore the database from a backup file. A safety backup is made first."""
        try:
            if not os.path.isfile(backup_path):
                raise FileNotFoundError(f"backup file not found: {backup_path}")
            if not self._is_valid_backup(backup_path):
                log_error("RESTORE", f"invalid backup file: {backup_path}")
                return False
            self.create_backup()
            db_manager.close_all()
            source = sqlite3.connect(backup_path)
            try:
                target = sqlite3.connect(db_manager.db_path)
                try:
                    source.backup(target)
                finally:
                    target.close()
            finally:
                source.close()
            log_system_event("RESTORE", f"restored database from {backup_path}")
            return True
        except (OSError, sqlite3.Error) as exc:
            log_error("RESTORE", str(exc))
            return False

    def list_backups(self) -> list:
        """Return backup files sorted from newest to oldest."""
        pattern = os.path.join(FILE_PATHS["backup_dir"], "library_backup_*.db")
        return sorted(glob.glob(pattern), reverse=True)

    def start_auto_backup(self, interval: Optional[int] = None) -> None:
        """Start periodic automatic backups in a background daemon timer."""
        with self._lock:
            if interval:
                self.interval = interval
            self.running = True
            self._schedule()
        log_system_event("AUTO_BACKUP", f"enabled every {self.interval} seconds")

    def stop_auto_backup(self) -> None:
        with self._lock:
            self.running = False
            if self._timer is not None:
                self._timer.cancel()
                self._timer = None

    def _schedule(self) -> None:
        if not self.running:
            return
        self._timer = threading.Timer(self.interval, self._run_scheduled)
        self._timer.daemon = True
        self._timer.start()

    def _run_scheduled(self) -> None:
        try:
            self.create_backup()
        except Exception as exc:
            log_error("AUTO_BACKUP", str(exc))
        finally:
            with self._lock:
                self._schedule()


backup_manager = BackupManager()
