"""Data backup and recovery using the SQLite backup API, with optional periodic automatic backups."""
import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import AUTO_BACKUP_INTERVAL_SECONDS, DB_TIMEOUT_SECONDS, FILE_PATHS, ensure_directories
from utils.database import DB_ERRORS, db_manager
from utils.logger import log_error, log_operation, log_system_event


class BackupService:
    """Creates, lists and restores database backups stored in data/backup."""

    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None
        self._lock = threading.Lock()

    def create_backup(self):
        """Create a timestamped backup file. Returns the file path or None on failure."""
        ensure_directories()
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        path = os.path.join(FILE_PATHS["backup_dir"], f"library_backup_{stamp}.db")
        source = None
        target = None
        try:
            source = sqlite3.connect(db_manager.db_path, timeout=DB_TIMEOUT_SECONDS)
            target = sqlite3.connect(path)
            source.backup(target)
        except DB_ERRORS as exc:
            log_error("create_backup", str(exc))
            return None
        finally:
            if target is not None:
                target.close()
            if source is not None:
                source.close()
        log_operation("backup", "system", f"Backup created: {path}")
        return path

    def list_backups(self):
        """Return the sorted list of backup files (empty list if none or unreadable)."""
        pattern = os.path.join(FILE_PATHS["backup_dir"], "library_backup_*.db")
        try:
            return sorted(glob.glob(pattern))
        except OSError as exc:
            log_error("list_backups", str(exc))
            return []

    def restore_backup(self, backup_path):
        """Restore the database from a backup file. A safety backup is made first. Returns True on success."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("restore_backup", f"Backup file not found: {backup_path}")
            return False
        self.create_backup()
        source = None
        target = None
        try:
            source = sqlite3.connect(backup_path, timeout=DB_TIMEOUT_SECONDS)
            tables = source.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'user'"
            ).fetchall()
            if not tables:
                log_error("restore_backup", f"Invalid backup file (no user table): {backup_path}")
                return False
            db_manager.close_all()
            target = sqlite3.connect(db_manager.db_path, timeout=DB_TIMEOUT_SECONDS)
            source.backup(target)
        except DB_ERRORS as exc:
            log_error("restore_backup", str(exc))
            return False
        finally:
            if target is not None:
                target.close()
            if source is not None:
                source.close()
        db_manager.close_all()
        log_operation("restore", "system", f"Database restored from {backup_path}")
        return True

    def is_running(self):
        return self._thread is not None and self._thread.is_alive()

    def start_auto_backup(self, interval=AUTO_BACKUP_INTERVAL_SECONDS):
        """Start a background thread that backs up the database immediately and then periodically."""
        with self._lock:
            if self.is_running():
                return
            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._run, args=(interval,), name="auto-backup", daemon=True
            )
            self._thread.start()
        log_system_event("auto_backup", f"Automatic backup started (interval {interval}s)")

    def _run(self, interval):
        while not self._stop_event.is_set():
            self.create_backup()
            if self._stop_event.wait(interval):
                break

    def stop_auto_backup(self):
        self._stop_event.set()
        log_system_event("auto_backup", "Automatic backup stop requested")


backup_service = BackupService()
