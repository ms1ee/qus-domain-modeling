"""Data backup and recovery using the SQLite online backup API, plus periodic scheduling."""
import glob
import os
import sqlite3
import threading
from datetime import datetime

from config import settings
from utils.database import db_manager
from utils.logger import log_error, log_operation, log_system_event


class BackupService:
    """Creates library_backup_*.db files in data/backup and restores from them."""

    def __init__(self, backup_dir=None, db=None):
        self.backup_dir = backup_dir or settings.FILE_PATHS["backup_dir"]
        self._db = db or db_manager
        self._stop_event = threading.Event()
        self._thread = None
        self._lock = threading.Lock()

    @staticmethod
    def _copy_database(src_path: str, dst_path: str):
        src = sqlite3.connect(src_path)
        dst = sqlite3.connect(dst_path)
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()

    def create_backup(self):
        """Create a timestamped backup. Returns the backup file path, or None on failure."""
        try:
            os.makedirs(self.backup_dir, exist_ok=True)
            name = f"library_backup_{datetime.now():%Y%m%d_%H%M%S_%f}.db"
            path = os.path.join(self.backup_dir, name)
            self._copy_database(self._db.db_path, path)
            log_operation("BACKUP", None, f"created {path}")
            return path
        except (OSError, sqlite3.Error) as exc:
            log_error("create_backup", str(exc))
            return None

    def list_backups(self) -> list:
        try:
            return sorted(glob.glob(os.path.join(self.backup_dir, "library_backup_*.db")))
        except OSError:
            return []

    def restore_backup(self, backup_path) -> bool:
        """Restore the database from a backup file. A safety backup of the current data is taken first."""
        path = (backup_path or "").strip()
        if not path or not os.path.isfile(path):
            log_error("restore_backup", f"backup file not found: {path}")
            return False
        try:
            check = sqlite3.connect(path)
            try:
                tables = {row[0] for row in check.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            finally:
                check.close()
            if "user" not in tables or "book" not in tables:
                log_error("restore_backup", f"not a library backup: {path}")
                return False
            self.create_backup()
            self._db.close_all()
            self._copy_database(path, self._db.db_path)
            self._db.close_all()
            log_operation("RESTORE", None, f"restored from {path}")
            return True
        except (OSError, sqlite3.Error) as exc:
            log_error("restore_backup", str(exc))
            return False

    def start_periodic_backup(self, interval_seconds=None) -> bool:
        """Start a daemon thread that creates backups periodically. Returns False if already running."""
        interval = interval_seconds or settings.BACKUP_INTERVAL_SECONDS
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return False
            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._run_periodic, args=(interval,), name="periodic-backup", daemon=True
            )
            self._thread.start()
        log_system_event("BACKUP_SCHEDULER", f"started, interval={interval}s")
        return True

    def _run_periodic(self, interval: int):
        while not self._stop_event.wait(interval):
            self.create_backup()

    def stop_periodic_backup(self):
        self._stop_event.set()
        thread = self._thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=2)


backup_service = BackupService()
