"""Data backup, recovery and periodic automatic backups (SQLite backup API)."""
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_DIR, BACKUP_INTERVAL_SECONDS
from utils.database import db_manager
from utils.logger import log_error, log_operation, log_system_event

BACKUP_PREFIX = "library_backup_"
BACKUP_SUFFIX = ".db"


class BackupService:
    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None
        self._lock = threading.Lock()

    @staticmethod
    def _copy_database(source, destination):
        src = sqlite3.connect(source, timeout=10)
        try:
            dst = sqlite3.connect(destination, timeout=10)
            try:
                src.backup(dst)
            finally:
                dst.close()
        finally:
            src.close()

    def create_backup(self, directory=BACKUP_DIR):
        """Create a backup file in data/backup and return its path, or None on failure."""
        try:
            os.makedirs(directory, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            path = os.path.join(directory, f"{BACKUP_PREFIX}{stamp}{BACKUP_SUFFIX}")
            self._copy_database(db_manager.db_path, path)
        except (sqlite3.Error, OSError) as exc:
            log_error("backup_create", str(exc))
            return None
        log_operation("backup_created", "system", path)
        return path

    def list_backups(self, directory=BACKUP_DIR) -> list:
        try:
            names = os.listdir(directory)
        except OSError:
            return []
        files = [
            os.path.join(directory, name)
            for name in names
            if name.startswith(BACKUP_PREFIX) and name.endswith(BACKUP_SUFFIX)
        ]
        return sorted(files)

    def restore_backup(self, backup_path) -> bool:
        """Replace the live database with the given backup file. A safety backup is taken first."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("backup_restore", f"backup file not found: {backup_path}")
            return False
        try:
            check = sqlite3.connect(backup_path, timeout=10)
            try:
                tables = check.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'user'"
                ).fetchall()
            finally:
                check.close()
            if not tables:
                log_error("backup_restore", f"not a library backup: {backup_path}")
                return False
            self.create_backup()
            self._copy_database(backup_path, db_manager.db_path)
        except (sqlite3.Error, OSError) as exc:
            log_error("backup_restore", str(exc))
            return False
        log_operation("backup_restored", "system", backup_path)
        return True

    def start_auto_backup(self, interval=BACKUP_INTERVAL_SECONDS):
        """Start a daemon thread that creates a backup every `interval` seconds."""
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return self._thread
            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._loop, args=(interval,), name="auto-backup", daemon=True
            )
            self._thread.start()
        log_system_event("auto_backup_started", f"interval_seconds={interval}")
        return self._thread

    def _loop(self, interval):
        while not self._stop_event.wait(interval):
            path = self.create_backup()
            log_system_event("auto_backup", path or "backup failed")

    def stop_auto_backup(self):
        self._stop_event.set()


backup_service = BackupService()
