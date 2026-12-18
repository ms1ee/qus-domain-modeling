"""Data backup and recovery for the SQLite database."""
import datetime
import glob
import os
import sqlite3
import threading

from config.settings import BACKUP_INTERVAL_SECONDS, FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_system_event


class BackupManager:
    def __init__(self, manager):
        self._db = manager
        self._stop_event = threading.Event()
        self._thread = None

    def backup_database(self):
        """Write a backup file to data/backup and return its path (None on failure)."""
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            target = os.path.join(FILE_PATHS["backup_dir"], f"library_backup_{stamp}.db")
            with self._db._write_lock:
                source = sqlite3.connect(self._db.db_path, timeout=10)
                try:
                    destination = sqlite3.connect(target)
                    try:
                        source.backup(destination)
                    finally:
                        destination.close()
                finally:
                    source.close()
            log_system_event("BACKUP", f"Backup created: {target}")
            return target
        except (sqlite3.Error, OSError) as exc:
            log_error("BACKUP", str(exc))
            return None

    def restore_database(self, backup_path):
        """Restore the database from a backup file. Returns True on success."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("RESTORE", f"backup file not found: {backup_path}")
            return False
        try:
            check = sqlite3.connect(backup_path)
            try:
                check.execute("SELECT COUNT(*) FROM sqlite_master").fetchone()
            finally:
                check.close()
            with self._db._write_lock:
                source = sqlite3.connect(backup_path)
                try:
                    destination = sqlite3.connect(self._db.db_path, timeout=10)
                    try:
                        source.backup(destination)
                    finally:
                        destination.close()
                finally:
                    source.close()
            log_system_event("RESTORE", f"Database restored from {backup_path}")
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("RESTORE", str(exc))
            return False

    def list_backups(self):
        """Return the backup files available in data/backup."""
        pattern = os.path.join(FILE_PATHS["backup_dir"], "library_backup_*.db")
        try:
            return sorted(glob.glob(pattern))
        except OSError as exc:
            log_error("BACKUP", str(exc))
            return []

    def start_periodic_backup(self, interval=None):
        """Start a daemon thread that performs automatic backups periodically."""
        if self._thread is not None and self._thread.is_alive():
            return
        seconds = interval or BACKUP_INTERVAL_SECONDS
        self._thread = threading.Thread(
            target=self._loop, args=(seconds,), name="periodic-backup", daemon=True
        )
        self._thread.start()
        log_system_event("BACKUP", f"Periodic backup started (every {seconds} seconds)")

    def _loop(self, interval):
        while not self._stop_event.wait(interval):
            self.backup_database()

    def stop(self):
        self._stop_event.set()


backup_manager = BackupManager(db_manager)
