"""Database backup and recovery with optional periodic automatic backups."""
import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_INTERVAL_SECONDS, DB_TIMEOUT_SECONDS, FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_system_event


class BackupManager:
    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None

    def backup_database(self):
        """Copy the live database into data/backup. Returns the backup path or None."""
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            target_path = os.path.join(FILE_PATHS["backup_dir"], f"library_backup_{stamp}.db")
            with db_manager.write_lock:
                source = sqlite3.connect(db_manager.db_path, timeout=DB_TIMEOUT_SECONDS)
                try:
                    destination = sqlite3.connect(target_path)
                    try:
                        source.backup(destination)
                    finally:
                        destination.close()
                finally:
                    source.close()
            log_system_event("BACKUP", f"created {target_path}")
            return target_path
        except (sqlite3.Error, OSError) as exc:
            log_error("backup", str(exc))
            return None

    def list_backups(self):
        """Return the backup files in data/backup, oldest first."""
        pattern = os.path.join(FILE_PATHS["backup_dir"], "library_backup_*.db")
        return sorted(glob.glob(pattern))

    @staticmethod
    def _is_valid_sqlite(path):
        conn = None
        try:
            conn = sqlite3.connect(path)
            row = conn.execute("PRAGMA integrity_check").fetchone()
            return row is not None and row[0] == "ok"
        except sqlite3.Error:
            return False
        finally:
            if conn is not None:
                conn.close()

    def restore_database(self, backup_path):
        """Restore the database from a backup file. A safety backup of the current data is made first."""
        try:
            if not backup_path or not os.path.isfile(backup_path):
                log_error("restore", f"backup file not found: {backup_path}")
                return False
            if not self._is_valid_sqlite(backup_path):
                log_error("restore", f"invalid backup file: {backup_path}")
                return False
            self.backup_database()
            with db_manager.write_lock:
                source = sqlite3.connect(backup_path)
                try:
                    destination = sqlite3.connect(db_manager.db_path, timeout=DB_TIMEOUT_SECONDS)
                    try:
                        source.backup(destination)
                    finally:
                        destination.close()
                finally:
                    source.close()
            log_system_event("RESTORE", f"restored from {backup_path}")
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("restore", str(exc))
            return False

    def start_periodic_backup(self, interval_seconds=BACKUP_INTERVAL_SECONDS):
        """Start a daemon thread that backs up the database at the given interval."""
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()

        def _loop():
            while not self._stop_event.wait(interval_seconds):
                self.backup_database()

        self._thread = threading.Thread(target=_loop, name="periodic-backup", daemon=True)
        self._thread.start()
        log_system_event("PERIODIC_BACKUP", f"started, interval={interval_seconds}s")

    def stop_periodic_backup(self):
        self._stop_event.set()


backup_manager = BackupManager()
