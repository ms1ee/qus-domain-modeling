"""Database backup, recovery and periodic automatic backup."""
import datetime
import glob
import os
import sqlite3
import threading

from config.settings import BACKUP_DIR, BACKUP_INTERVAL_SECONDS
from utils.database import db_manager, init_database
from utils.logger import log_error, log_operation, log_system_event

BACKUP_PATTERN = "library_backup_*.db"
REQUIRED_TABLES = {"user", "book", "user_book"}


class BackupManager:
    """Creates, lists, restores and schedules database backups."""

    def __init__(self):
        self._timer = None
        self._lock = threading.Lock()
        self.interval = BACKUP_INTERVAL_SECONDS

    def create_backup(self):
        """Create a backup in data/backup. Returns the file path, or None on failure."""
        try:
            os.makedirs(BACKUP_DIR, exist_ok=True)
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            dest = os.path.join(BACKUP_DIR, f"library_backup_{stamp}.db")
            with db_manager.write_lock:
                source = sqlite3.connect(db_manager.db_path, timeout=10)
                try:
                    target = sqlite3.connect(dest)
                    try:
                        source.backup(target)
                    finally:
                        target.close()
                finally:
                    source.close()
            log_operation("backup", "system", f"created {dest}")
            return dest
        except (sqlite3.Error, OSError) as exc:
            log_error("backup", str(exc))
            return None

    def list_backups(self):
        """Return the sorted list of backup file paths."""
        return sorted(glob.glob(os.path.join(BACKUP_DIR, BACKUP_PATTERN)))

    def _is_valid_backup(self, path):
        try:
            conn = sqlite3.connect(path)
            try:
                rows = conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
            finally:
                conn.close()
        except sqlite3.Error as exc:
            log_error("restore", f"invalid backup file {path}: {exc}")
            return False
        names = {row[0] for row in rows}
        if REQUIRED_TABLES.issubset(names):
            return True
        log_error("restore", f"backup {path} is missing required tables")
        return False

    def restore_backup(self, path):
        """Restore the database from a backup file. A safety copy of the current data is made first."""
        if not path or not os.path.isfile(path):
            log_error("restore", f"backup file not found: {path}")
            return False
        if not self._is_valid_backup(path):
            return False
        safety = self.create_backup()
        try:
            source = sqlite3.connect(path, timeout=10)
            try:
                with db_manager.write_lock:
                    db_manager.reset_pool()
                    target = sqlite3.connect(db_manager.db_path, timeout=10)
                    try:
                        source.backup(target)
                    finally:
                        target.close()
            finally:
                source.close()
        except (sqlite3.Error, OSError) as exc:
            log_error("restore", str(exc))
            return False
        init_database()
        log_system_event("restore", f"restored from {path}; safety copy: {safety}")
        return True

    def start_periodic_backup(self, interval=None):
        """Start automatic backups every interval seconds (daemon timer)."""
        with self._lock:
            if self._timer is not None:
                return
            if interval:
                self.interval = interval
            self._schedule()
        log_system_event("periodic backup", f"scheduled every {self.interval} seconds")

    def _schedule(self):
        self._timer = threading.Timer(self.interval, self._on_timer)
        self._timer.daemon = True
        self._timer.start()

    def _on_timer(self):
        self.create_backup()
        with self._lock:
            self._schedule()

    def stop_periodic_backup(self):
        with self._lock:
            if self._timer is not None:
                self._timer.cancel()
                self._timer = None


backup_manager = BackupManager()
