"""Data backup, recovery and periodic automatic backups."""

import datetime
import glob
import os
import sqlite3
import threading

from config.settings import (
    AUTO_BACKUP_INTERVAL_HOURS,
    DB_TIMEOUT_SECONDS,
    FILE_PATHS,
    MAX_BACKUP_FILES,
)
from utils.database import db_manager, init_database
from utils.logger import log_error, log_system_event

SQLITE_HEADER = b"SQLite format 3\x00"


class BackupService:
    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None
        self._lock = threading.Lock()

    def create_backup(self):
        """Create library_backup_*.db in data/backup. Returns the path or None."""
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            target = os.path.join(FILE_PATHS["backup_dir"], f"library_backup_{stamp}.db")
            source = sqlite3.connect(db_manager.db_path, timeout=DB_TIMEOUT_SECONDS)
            try:
                destination = sqlite3.connect(target)
                try:
                    source.backup(destination)
                finally:
                    destination.close()
            finally:
                source.close()
            self._prune()
            log_system_event("BACKUP", f"Backup created: {target}")
            return target
        except (OSError, sqlite3.Error) as exc:
            log_error("BACKUP", str(exc))
            return None

    def list_backups(self) -> list:
        return sorted(glob.glob(os.path.join(FILE_PATHS["backup_dir"], "library_backup_*.db")))

    def _prune(self) -> None:
        backups = self.list_backups()
        while len(backups) > MAX_BACKUP_FILES:
            oldest = backups.pop(0)
            try:
                os.remove(oldest)
                log_system_event("BACKUP", f"Pruned old backup {oldest}")
            except OSError as exc:
                log_error("BACKUP_PRUNE", str(exc))
                break

    def restore_backup(self, backup_path) -> tuple:
        """Replace the live database with a backup file (a safety copy is made first)."""
        if not backup_path or not os.path.isfile(backup_path):
            return False, "Backup file not found."
        try:
            with open(backup_path, "rb") as handle:
                header = handle.read(16)
        except OSError as exc:
            log_error("RESTORE", str(exc))
            return False, "The backup file cannot be read (permission or I/O error)."
        if header != SQLITE_HEADER:
            return False, "The selected file is not a valid SQLite backup."
        safety = self.create_backup()
        try:
            db_manager.close_all()
            source = sqlite3.connect(backup_path)
            try:
                destination = sqlite3.connect(db_manager.db_path)
                try:
                    source.backup(destination)
                finally:
                    destination.close()
            finally:
                source.close()
        except (OSError, sqlite3.Error) as exc:
            log_error("RESTORE", str(exc))
            return False, "Restore failed. The database may be unchanged; see the log for details."
        if not init_database():
            return False, "Restore completed but the schema could not be verified."
        log_system_event("RESTORE", f"Database restored from {backup_path}")
        return True, (
            f"Database restored from {os.path.basename(backup_path)}. "
            f"Safety copy: {os.path.basename(safety) if safety else 'not created'}."
        )

    def _loop(self, interval_seconds: float) -> None:
        while not self._stop_event.wait(interval_seconds):
            self.create_backup()

    def start_auto_backup(self, interval_hours=AUTO_BACKUP_INTERVAL_HOURS) -> None:
        """Start a daemon thread that performs periodic automatic backups."""
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop_event.clear()
            interval = max(60.0, float(interval_hours) * 3600.0)
            self._thread = threading.Thread(
                target=self._loop, args=(interval,), name="auto-backup", daemon=True
            )
            self._thread.start()
        log_system_event("BACKUP", f"Automatic backup scheduled every {interval_hours} hour(s)")

    def stop_auto_backup(self) -> None:
        self._stop_event.set()


backup_service = BackupService()
