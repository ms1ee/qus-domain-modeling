"""Database backup, restore and periodic automatic backup."""
import datetime
import os
import sqlite3
import threading
from typing import List, Optional

from config.settings import BACKUP_INTERVAL_HOURS, FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_system_event

BACKUP_PREFIX = "library_backup_"
BACKUP_SUFFIX = ".db"
REQUIRED_TABLES = {"user", "book", "user_book"}


class BackupManager:
    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None
        self._lock = threading.Lock()

    @property
    def backup_dir(self) -> str:
        return FILE_PATHS["backup_dir"]

    @staticmethod
    def _copy_database(source_path, target_path):
        src = sqlite3.connect(source_path)
        try:
            dst = sqlite3.connect(target_path)
            try:
                src.backup(dst)
            finally:
                dst.close()
        finally:
            src.close()

    def backup_database(self) -> Optional[str]:
        """Create a timestamped backup file. Returns the file path or None on failure."""
        try:
            os.makedirs(self.backup_dir, exist_ok=True)
            if not os.path.isfile(db_manager.db_path):
                log_error("backup", f"database file not found: {db_manager.db_path}")
                return None
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            target = os.path.join(self.backup_dir, f"{BACKUP_PREFIX}{stamp}{BACKUP_SUFFIX}")
            self._copy_database(db_manager.db_path, target)
            log_system_event("BACKUP", f"created {target}")
            return target
        except (sqlite3.Error, OSError) as exc:
            log_error("backup", str(exc))
            return None

    def _is_valid_library_db(self, path) -> bool:
        try:
            conn = sqlite3.connect(path)
            try:
                names = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            finally:
                conn.close()
        except sqlite3.Error as exc:
            log_error("restore", f"invalid backup file {path}: {exc}")
            return False
        if not REQUIRED_TABLES.issubset(names):
            log_error("restore", f"backup file lacks library tables: {path}")
            return False
        return True

    def restore_database(self, backup_path) -> bool:
        """Restore the database from a backup file. A safety copy of the current data is made first."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("restore", f"backup file not found: {backup_path}")
            return False
        if not self._is_valid_library_db(backup_path):
            return False
        safety = self.backup_database()
        try:
            self._copy_database(backup_path, db_manager.db_path)
            log_system_event("RESTORE", f"restored from {backup_path}; safety copy={safety}")
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("restore", str(exc))
            return False

    def list_backups(self) -> List[str]:
        """Return backup file paths, newest first."""
        try:
            if not os.path.isdir(self.backup_dir):
                return []
            files = [
                os.path.join(self.backup_dir, name)
                for name in os.listdir(self.backup_dir)
                if name.startswith(BACKUP_PREFIX) and name.endswith(BACKUP_SUFFIX)
            ]
            return sorted(files, reverse=True)
        except OSError as exc:
            log_error("list_backups", str(exc))
            return []

    def _loop(self, hours):
        interval = max(1.0, hours * 3600.0)
        while not self._stop_event.wait(interval):
            self.backup_database()

    def start_auto_backup(self, interval_hours=BACKUP_INTERVAL_HOURS):
        """Start the periodic automatic backup thread (daemon)."""
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._loop, args=(interval_hours,), daemon=True, name="auto-backup"
            )
            self._thread.start()
            log_system_event("AUTO_BACKUP", f"scheduled every {interval_hours} hour(s)")

    def stop_auto_backup(self):
        self._stop_event.set()


backup_manager = BackupManager()
