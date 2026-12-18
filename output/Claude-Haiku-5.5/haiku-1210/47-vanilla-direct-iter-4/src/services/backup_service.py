"""Backup and recovery of the SQLite database, including periodic automatic backups."""
import datetime
import glob
import os
import sqlite3
import threading

from config.settings import BACKUP_INTERVAL_SECONDS, DB_TIMEOUT_SECONDS, FILE_PATHS
from utils.database import db_manager, init_database
from utils.logger import log_error, log_system_event
from utils.validators import clean_text


class BackupService:
    """Creates, lists and restores database backups."""

    def __init__(self):
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread = None

    def create_backup(self):
        """Create a backup in data/backup. Returns (success, message)."""
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            target = os.path.join(FILE_PATHS["backup_dir"], f"library_backup_{stamp}.db")
            with self._lock:
                source = sqlite3.connect(db_manager.db_path, timeout=DB_TIMEOUT_SECONDS)
                try:
                    destination = sqlite3.connect(target)
                    try:
                        source.backup(destination)
                    finally:
                        destination.close()
                finally:
                    source.close()
            log_system_event("BACKUP_CREATED", target)
            return True, f"Backup created: {target}"
        except (OSError, sqlite3.Error) as exc:
            log_error("BACKUP", str(exc))
            return False, "Backup failed. Check the log file for details."

    def list_backups(self):
        """Return backup file paths sorted from oldest to newest."""
        pattern = os.path.join(FILE_PATHS["backup_dir"], "library_backup_*.db")
        try:
            return sorted(glob.glob(pattern))
        except OSError:
            return []

    def restore_backup(self, backup_path):
        """Restore the database from a backup file. Returns (success, message)."""
        path = clean_text(backup_path)
        if not path or not os.path.isfile(path):
            return False, "Backup file not found."
        try:
            check = sqlite3.connect(path)
            try:
                tables = {
                    row[0]
                    for row in check.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
                }
            finally:
                check.close()
            if "user" not in tables or "book" not in tables:
                return False, "The selected file is not a valid library backup."
            with self._lock:
                db_manager.close_all()
                os.makedirs(os.path.dirname(os.path.abspath(db_manager.db_path)), exist_ok=True)
                source = sqlite3.connect(path)
                try:
                    destination = sqlite3.connect(db_manager.db_path)
                    try:
                        source.backup(destination)
                    finally:
                        destination.close()
                finally:
                    source.close()
            init_database()
        except (OSError, sqlite3.Error) as exc:
            log_error("RESTORE", str(exc))
            return False, "Restore failed. The file may be corrupted or unreadable."
        log_system_event("BACKUP_RESTORED", path)
        return True, f"Database restored from {os.path.basename(path)}."

    def start_periodic_backup(self, interval_seconds=BACKUP_INTERVAL_SECONDS):
        """Start a daemon thread that creates a backup every interval_seconds."""
        if self._thread is not None and self._thread.is_alive():
            return

        def loop():
            while not self._stop_event.wait(interval_seconds):
                self.create_backup()

        self._thread = threading.Thread(target=loop, name="periodic-backup", daemon=True)
        self._thread.start()
        log_system_event("BACKUP_SCHEDULED", f"Automatic backup every {interval_seconds} seconds")

    def stop_periodic_backup(self):
        self._stop_event.set()


backup_service = BackupService()
