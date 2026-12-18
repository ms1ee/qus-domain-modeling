"""Backup and recovery of the SQLite database, with optional periodic backups."""
import datetime
import glob
import os
import sqlite3
import threading

from config.settings import BACKUP_DIR, BACKUP_INTERVAL_SECONDS, DB_TIMEOUT_SECONDS, ensure_directories
from utils.database import db_manager
from utils.logger import log_error, log_system_event

REQUIRED_TABLES = {"user", "book", "user_book"}


class BackupService:
    """Creates and restores database backups; runs periodic backups in a daemon thread."""

    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None

    def create_backup(self):
        """Create a consistent backup file in data/backup. Returns its path or None."""
        target = None
        try:
            ensure_directories()
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            target = os.path.join(BACKUP_DIR, f"library_backup_{stamp}.db")
            source = sqlite3.connect(db_manager.db_path, timeout=DB_TIMEOUT_SECONDS)
            try:
                destination = sqlite3.connect(target)
                try:
                    source.backup(destination)
                finally:
                    destination.close()
            finally:
                source.close()
        except (sqlite3.Error, OSError) as exc:
            log_error("backup_create", str(exc))
            return None
        log_system_event("BACKUP", f"Backup created: {target}")
        return target

    def list_backups(self):
        """Backup files, newest first."""
        files = glob.glob(os.path.join(BACKUP_DIR, "library_backup_*"))
        return sorted(files, reverse=True)

    def restore_backup(self, backup_path):
        """Restore the database from a .db or .sql backup. Returns (bool, message)."""
        if not backup_path or not os.path.isfile(backup_path):
            return False, "Backup file not found."
        extension = os.path.splitext(backup_path)[1].lower()
        if extension not in (".db", ".sql"):
            return False, "Backup file must have a .db or .sql extension."
        source = None
        try:
            if extension == ".sql":
                with open(backup_path, encoding="utf-8") as handle:
                    script = handle.read()
                source = sqlite3.connect(":memory:")
                source.executescript(script)
            else:
                source = sqlite3.connect(backup_path)
            tables = {row[0] for row in source.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            if not REQUIRED_TABLES.issubset(tables):
                return False, "The backup does not contain the required library tables."
            safety_copy = self.create_backup()
            with db_manager.write_lock:
                db_manager.close_all()
                destination = sqlite3.connect(db_manager.db_path, timeout=DB_TIMEOUT_SECONDS)
                try:
                    source.backup(destination)
                finally:
                    destination.close()
        except (sqlite3.Error, OSError, UnicodeDecodeError) as exc:
            log_error("backup_restore", str(exc))
            return False, f"Restore failed: {exc}"
        finally:
            if source is not None:
                source.close()
        log_system_event("RESTORE", f"Database restored from {backup_path}")
        note = f" Previous database saved to {safety_copy}." if safety_copy else ""
        return True, f"Database restored from {backup_path}.{note}"

    def start_periodic_backup(self, interval_seconds=BACKUP_INTERVAL_SECONDS, run_immediately=True):
        """Start the periodic backup thread. Returns False if it is already running."""
        if self._thread is not None and self._thread.is_alive():
            return False
        self._stop_event.clear()

        def worker():
            if run_immediately:
                self.create_backup()
            while not self._stop_event.wait(interval_seconds):
                self.create_backup()

        self._thread = threading.Thread(target=worker, name="periodic-backup", daemon=True)
        self._thread.start()
        log_system_event("BACKUP_SCHEDULE", f"Periodic backup every {interval_seconds} seconds")
        return True

    def stop_periodic_backup(self):
        self._stop_event.set()


backup_service = BackupService()
