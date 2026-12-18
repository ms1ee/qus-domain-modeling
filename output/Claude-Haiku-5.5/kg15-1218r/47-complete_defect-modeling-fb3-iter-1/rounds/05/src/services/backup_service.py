"""Backup, recovery and periodic automatic backup of the SQLite database."""

import datetime
import os
import sqlite3
import threading

from config.settings import BACKUP_INTERVAL_SECONDS, DB_TIMEOUT_SECONDS, FILE_PATHS, ensure_directories
from utils.database import db_manager
from utils.logger import log_error, log_operation, log_system_event

BACKUP_PREFIX = "library_backup_"


class PeriodicBackupScheduler:
    """Runs backups in a daemon thread at a fixed interval."""

    def __init__(self, interval_seconds):
        self.interval_seconds = interval_seconds
        self._stop_event = threading.Event()
        self._thread = None

    def start(self):
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, name="periodic-backup", daemon=True)
        self._thread.start()
        log_system_event("periodic backup started", f"interval={self.interval_seconds}s")

    def _run(self):
        while not self._stop_event.wait(self.interval_seconds):
            backup_service.backup_database()

    def stop(self):
        self._stop_event.set()


class BackupService:
    def __init__(self):
        self._scheduler = None

    def backup_database(self):
        """Create a timestamped backup in data/backup. Returns the file path or None."""
        ensure_directories()
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        destination = os.path.join(FILE_PATHS["backup_dir"], f"{BACKUP_PREFIX}{stamp}.db")
        try:
            source_conn = sqlite3.connect(db_manager.db_path, timeout=DB_TIMEOUT_SECONDS)
            try:
                target_conn = sqlite3.connect(destination)
                try:
                    source_conn.backup(target_conn)
                finally:
                    target_conn.close()
            finally:
                source_conn.close()
            log_system_event("backup created", destination)
            return destination
        except (sqlite3.Error, OSError) as exc:
            log_error("backup", str(exc))
            return None

    def list_backups(self):
        """Return the sorted list of backup file paths."""
        try:
            names = os.listdir(FILE_PATHS["backup_dir"])
        except OSError:
            return []
        files = [
            os.path.join(FILE_PATHS["backup_dir"], name)
            for name in names
            if name.startswith(BACKUP_PREFIX) and name.endswith(".db")
        ]
        return sorted(files)

    def restore_database(self, backup_path):
        """Replace the current database with a backup file. Returns (bool, message)."""
        if not backup_path or not os.path.isfile(backup_path):
            return False, "Backup file not found."
        try:
            check = sqlite3.connect(backup_path)
            try:
                tables = {
                    row[0]
                    for row in check.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
                }
            finally:
                check.close()
        except (sqlite3.Error, OSError) as exc:
            log_error("restore", str(exc))
            return False, "The selected file is not a readable database backup."
        if not {"user", "book", "user_book"}.issubset(tables):
            return False, "The selected file does not contain the library tables."

        safety_copy = self.backup_database()
        try:
            db_manager.close_all()
            source = sqlite3.connect(backup_path)
            try:
                target = sqlite3.connect(db_manager.db_path, timeout=DB_TIMEOUT_SECONDS)
                try:
                    source.backup(target)
                finally:
                    target.close()
            finally:
                source.close()
        except (sqlite3.Error, OSError) as exc:
            log_error("restore", str(exc))
            return False, "Restore failed because of a database or file error."
        log_operation("restore", "admin", f"restored from {backup_path}")
        note = f" A safety copy was saved to {safety_copy}." if safety_copy else ""
        return True, f"Database restored from '{os.path.basename(backup_path)}'.{note}"

    def start_periodic_backup(self, interval_seconds=BACKUP_INTERVAL_SECONDS):
        """Start automatic periodic backups and return the scheduler."""
        if self._scheduler is None:
            self._scheduler = PeriodicBackupScheduler(interval_seconds)
        self._scheduler.start()
        return self._scheduler


backup_service = BackupService()
