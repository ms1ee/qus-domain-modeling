"""Database backup, recovery and periodic automatic backup."""
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_INTERVAL_SECONDS, FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_operation, log_system_event

BACKUP_PREFIX = "library_backup_"
BACKUP_SUFFIX = ".db"


class BackupManager:
    """Creates, lists and restores SQLite backups stored in data/backup."""

    def __init__(self):
        self.backup_dir = FILE_PATHS["backup_dir"]
        self._stop_event = threading.Event()
        self._thread = None

    @staticmethod
    def _copy_database(source_path, target_path):
        source = sqlite3.connect(source_path, timeout=10)
        target = None
        try:
            target = sqlite3.connect(target_path, timeout=10)
            source.backup(target)
        finally:
            if target is not None:
                target.close()
            source.close()

    def backup_database(self, user="system"):
        """Create a timestamped backup file and return its path, or None on failure."""
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        target = os.path.join(self.backup_dir, f"{BACKUP_PREFIX}{stamp}{BACKUP_SUFFIX}")
        try:
            os.makedirs(self.backup_dir, exist_ok=True)
            self._copy_database(db_manager.db_path, target)
        except (OSError, sqlite3.Error) as exc:
            log_error("backup", str(exc))
            return None
        log_operation("backup", user, f"database backed up to {target}")
        return target

    def list_backups(self):
        """Return backup file paths, newest first (empty list if none or on error)."""
        try:
            names = os.listdir(self.backup_dir)
        except OSError as exc:
            log_error("list backups", str(exc))
            return []
        files = [os.path.join(self.backup_dir, name) for name in names
                 if name.startswith(BACKUP_PREFIX) and name.endswith(BACKUP_SUFFIX)]
        return sorted(files, reverse=True)

    def restore_database(self, backup_path, user="system"):
        """Replace the live database with the given backup. A safety copy is made first."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("restore", f"backup file not found: {backup_path}")
            return False
        try:
            check = sqlite3.connect(backup_path, timeout=10)
            try:
                check.execute("SELECT COUNT(*) FROM user").fetchone()
                check.execute("SELECT COUNT(*) FROM book").fetchone()
            finally:
                check.close()
        except sqlite3.Error as exc:
            log_error("restore", f"invalid backup {backup_path}: {exc}")
            return False
        self.backup_database(user)
        try:
            db_manager.close()
            self._copy_database(backup_path, db_manager.db_path)
        except (OSError, sqlite3.Error) as exc:
            log_error("restore", str(exc))
            return False
        log_operation("restore", user, f"database restored from {backup_path}")
        return True

    def start_periodic_backup(self, interval_seconds=BACKUP_INTERVAL_SECONDS):
        """Start a daemon thread that backs up the database immediately and then periodically."""
        if self._thread is not None and self._thread.is_alive():
            return False
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_periodic, args=(interval_seconds,),
                                        name="auto-backup", daemon=True)
        self._thread.start()
        log_system_event("auto backup", f"periodic backup started (every {interval_seconds} s)")
        return True

    def _run_periodic(self, interval_seconds):
        while not self._stop_event.is_set():
            self.backup_database(user="auto-backup")
            if self._stop_event.wait(interval_seconds):
                break

    def stop_periodic_backup(self):
        self._stop_event.set()


backup_manager = BackupManager()
