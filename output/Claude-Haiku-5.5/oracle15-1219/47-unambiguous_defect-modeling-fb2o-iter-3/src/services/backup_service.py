"""Backup, recovery and periodic automatic backup of the SQLite database."""

import os
import sqlite3
import threading
from datetime import datetime
from typing import List, Optional, Tuple

from config.settings import AUTO_BACKUP_INTERVAL_SECONDS, DB_TIMEOUT_SECONDS, FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_operation, log_system_event


class BackupService:
    """Creates and restores database backups under data/backup."""

    def __init__(self):
        self.interval = AUTO_BACKUP_INTERVAL_SECONDS
        self._copy_lock = threading.Lock()
        self._state_lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None

    @staticmethod
    def _copy_database(source_path, target_path):
        """Copy a SQLite database using the online backup API."""
        source = sqlite3.connect(source_path, timeout=DB_TIMEOUT_SECONDS)
        try:
            target = sqlite3.connect(target_path, timeout=DB_TIMEOUT_SECONDS)
            try:
                source.backup(target)
            finally:
                target.close()
        finally:
            source.close()

    def create_backup(self) -> Optional[str]:
        """Create library_backup_YYYYmmdd_HHMMSS.db in data/backup. Returns the path or None."""
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            target = os.path.join(FILE_PATHS["backup_dir"], f"library_backup_{stamp}.db")
            with self._copy_lock:
                self._copy_database(db_manager.db_path, target)
        except (sqlite3.Error, OSError) as exc:
            log_error("BACKUP", str(exc))
            return None
        log_operation("BACKUP", None, f"created {target}")
        return target

    def restore_backup(self, backup_path) -> Tuple[bool, str]:
        """Restore the database from a backup file. A safety snapshot is taken first."""
        if not backup_path or not os.path.isfile(backup_path):
            return False, "Backup file not found."
        try:
            check = sqlite3.connect(backup_path, timeout=DB_TIMEOUT_SECONDS)
            try:
                result = check.execute("PRAGMA integrity_check").fetchone()[0]
            finally:
                check.close()
        except (sqlite3.Error, OSError):
            return False, "The selected file is not a valid SQLite backup."
        if result != "ok":
            return False, "The backup file is corrupted and was not restored."

        safety = self.create_backup()
        db_manager.close_all()
        try:
            with self._copy_lock:
                self._copy_database(backup_path, db_manager.db_path)
        except (sqlite3.Error, OSError) as exc:
            log_error("RESTORE", str(exc))
            return False, "Restore failed because of a file or database error."
        log_operation("RESTORE", None, f"restored from {backup_path}")
        message = f"Database restored from {os.path.basename(backup_path)}."
        if safety:
            message += f" A safety snapshot was saved as {os.path.basename(safety)}."
        return True, message

    def list_backups(self) -> List[str]:
        folder = FILE_PATHS["backup_dir"]
        try:
            names = os.listdir(folder)
        except OSError:
            return []
        files = [os.path.join(folder, name) for name in names
                 if name.startswith("library_backup_") and name.endswith((".db", ".sql"))]
        return sorted(files)

    def start_auto_backup(self, interval_seconds=None) -> bool:
        """Start the periodic backup thread. Returns False if it is already running."""
        with self._state_lock:
            if self._thread is not None and self._thread.is_alive():
                return False
            self.interval = interval_seconds or AUTO_BACKUP_INTERVAL_SECONDS
            self._stop_event.clear()
            self._thread = threading.Thread(target=self._run_periodic, name="auto-backup", daemon=True)
            self._thread.start()
        log_system_event("AUTO_BACKUP", f"started, interval={self.interval}s")
        return True

    def _run_periodic(self):
        while not self._stop_event.wait(self.interval):
            self.create_backup()

    def stop_auto_backup(self) -> bool:
        with self._state_lock:
            if self._thread is None or not self._thread.is_alive():
                return False
            self._stop_event.set()
            self._thread.join(timeout=2)
        log_system_event("AUTO_BACKUP", "stopped")
        return True

    def is_auto_backup_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()


backup_service = BackupService()
