"""Database backup, restore and periodic automatic backup."""
import glob
import os
import sqlite3
import threading
from datetime import datetime

from config import settings
from utils.database import db_manager, init_database
from utils.logger import log_error, log_operation

REQUIRED_TABLES = {"user", "book", "user_book"}


class BackupService:
    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None
        self._lock = threading.Lock()

    @property
    def backup_dir(self):
        return settings.FILE_PATHS["backup_dir"]

    @staticmethod
    def _copy_database(source, target):
        src = sqlite3.connect(source, timeout=10)
        try:
            dst = sqlite3.connect(target, timeout=10)
            try:
                src.backup(dst)
            finally:
                dst.close()
        finally:
            src.close()

    def create_backup(self):
        """Create library_backup_<timestamp>.db in data/backup. Returns the path or None."""
        try:
            os.makedirs(self.backup_dir, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            path = os.path.join(self.backup_dir, f"library_backup_{stamp}.db")
            self._copy_database(db_manager.db_path, path)
            log_operation("BACKUP", "system", f"created {path}")
            return path
        except (sqlite3.Error, OSError) as exc:
            log_error("backup", str(exc))
            return None

    def restore_backup(self, path):
        """Restore the database from a backup file. Returns True on success."""
        if not path or not os.path.isfile(path):
            log_error("restore", f"backup file not found: {path}")
            return False
        try:
            check = sqlite3.connect(path, timeout=10)
            try:
                names = {r[0] for r in check.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()}
            finally:
                check.close()
            if not REQUIRED_TABLES.issubset(names):
                log_error("restore", f"backup is missing required tables: {path}")
                return False
            self.create_backup()  # safety snapshot of the current data
            db_manager.close_all()
            self._copy_database(path, db_manager.db_path)
            db_manager.close_all()
            init_database(verbose=False)
            log_operation("RESTORE", "system", f"restored from {path}")
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("restore", str(exc))
            return False

    def list_backups(self):
        return sorted(glob.glob(os.path.join(self.backup_dir, "library_backup_*.db")))

    def start_periodic_backup(self, interval_seconds=None):
        interval = interval_seconds or settings.BACKUP_INTERVAL_SECONDS
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return False
            self._stop_event.clear()
            self._thread = threading.Thread(target=self._loop, args=(interval,),
                                            name="auto-backup", daemon=True)
            self._thread.start()
        log_operation("AUTO_BACKUP", "system", f"started interval={interval}s")
        return True

    def _loop(self, interval):
        while not self._stop_event.wait(interval):
            self.create_backup()

    def stop_periodic_backup(self):
        self._stop_event.set()


backup_service = BackupService()
