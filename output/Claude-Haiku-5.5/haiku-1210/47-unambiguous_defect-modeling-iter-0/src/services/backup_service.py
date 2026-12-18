"""Database backup, restore and periodic automatic backup."""
import glob
import os
import sqlite3
import threading
import time
from contextlib import closing
from datetime import datetime

from config.settings import (
    BACKUP_CHECK_INTERVAL_SECONDS,
    BACKUP_INTERVAL_SECONDS,
    FILE_PATHS,
    ensure_directories,
)
from utils.database import db_manager
from utils.logger import log_error, log_operation, log_system_event


class BackupService:
    def __init__(self):
        self._thread = None
        self._stop_event = threading.Event()

    @staticmethod
    def list_backups():
        """Backup files, newest first."""
        pattern = os.path.join(FILE_PATHS["backup_dir"], "library_backup_*.db")
        return sorted(glob.glob(pattern), reverse=True)

    def backup_database(self):
        """Copy the live database into data/backup. Returns the backup path or None."""
        try:
            ensure_directories()
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            destination = os.path.join(FILE_PATHS["backup_dir"], f"library_backup_{stamp}.db")
            with closing(sqlite3.connect(db_manager.db_path)) as source, \
                    closing(sqlite3.connect(destination)) as target:
                source.backup(target)
        except (sqlite3.Error, OSError) as exc:
            log_error("backup_database", str(exc))
            return None
        log_system_event("BACKUP", f"database backed up to {destination}")
        return destination

    def restore_backup(self, backup_path):
        """Replace the live database with a backup file. Returns (success, message)."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("restore_backup", f"backup file not found: {backup_path}")
            return False, "Backup file not found."
        try:
            with closing(sqlite3.connect(backup_path)) as check:
                names = {row[0] for row in check.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()}
        except (sqlite3.Error, OSError) as exc:
            log_error("restore_backup", str(exc))
            return False, "The selected file is not a valid database backup."
        if not {"user", "book", "user_book"} <= names:
            return False, "The selected file does not contain the library tables."

        self.backup_database()  # safety copy of the current data before overwriting
        db_manager.close_all()
        try:
            with closing(sqlite3.connect(backup_path)) as source, \
                    closing(sqlite3.connect(db_manager.db_path)) as target:
                source.backup(target)
        except (sqlite3.Error, OSError) as exc:
            log_error("restore_backup", str(exc))
            return False, "Restore failed. The database may be unchanged; check the logs."
        try:
            db_manager.init_tables()
        except Exception as exc:
            log_error("restore_backup", str(exc))
        log_operation("RESTORE", "system", f"database restored from {backup_path}")
        return True, f"Database restored from {os.path.basename(backup_path)}."

    def _backup_due(self):
        backups = self.list_backups()
        if not backups:
            return True
        age = time.time() - os.path.getmtime(backups[0])
        return age >= BACKUP_INTERVAL_SECONDS

    def _periodic_loop(self):
        while not self._stop_event.is_set():
            try:
                if self._backup_due():
                    self.backup_database()
            except Exception as exc:
                log_error("periodic_backup", str(exc))
            self._stop_event.wait(BACKUP_CHECK_INTERVAL_SECONDS)

    def start_periodic_backup(self):
        """Start a daemon thread that creates a backup at least once per backup interval."""
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._periodic_loop, name="backup-scheduler", daemon=True)
        self._thread.start()

    def stop_periodic_backup(self):
        self._stop_event.set()


backup_service = BackupService()
