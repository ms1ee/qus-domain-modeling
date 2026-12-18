"""Database backup, restore and periodic automatic backup."""

import datetime
import glob
import os
import sqlite3
import threading

from config.settings import AUTO_BACKUP_INTERVAL_HOURS, FILE_PATHS
from utils.database import DatabaseError, db_manager
from utils.logger import log_error, log_system_event


class BackupManager:
    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None

    @staticmethod
    def _copy_database(source, destination):
        if not os.path.isfile(source):
            raise FileNotFoundError(f"source database not found: {source}")
        src = sqlite3.connect(source, timeout=10)
        try:
            dst = sqlite3.connect(destination, timeout=10)
            try:
                src.backup(dst)
            finally:
                dst.close()
        finally:
            src.close()

    def backup_database(self):
        """Create library_backup_*.db in data/backup. Returns the backup path or None."""
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            destination = os.path.join(FILE_PATHS["backup_dir"], f"library_backup_{stamp}.db")
            self._copy_database(db_manager.db_path, destination)
            log_system_event("BACKUP", f"created {destination}")
            return destination
        except (sqlite3.Error, OSError) as exc:
            log_error("backup", str(exc))
            print("Backup failed. Please check the disk and permissions; details are in the system log.")
            return None

    def restore_database(self, backup_path):
        """Restore the live database from a backup file. A safety backup is taken first."""
        try:
            if not backup_path or not os.path.isfile(backup_path):
                print("Backup file not found.")
                return False
            if not backup_path.lower().endswith(".db"):
                print("Only library_backup_*.db files can be restored.")
                return False
            self.backup_database()
            db_manager.close_all()
            self._copy_database(backup_path, db_manager.db_path)
            db_manager.initialize_schema()
            log_system_event("RESTORE", f"database restored from {backup_path}")
            return True
        except (sqlite3.Error, OSError, DatabaseError) as exc:
            log_error("restore", str(exc))
            print("Restore failed. The current data was kept; see the system log for details.")
            return False

    def list_backups(self):
        pattern = os.path.join(FILE_PATHS["backup_dir"], "library_backup_*.db")
        return sorted(glob.glob(pattern))

    def start_auto_backup(self, interval_hours=None):
        """Start a daemon thread that backs up the database periodically."""
        if self._thread is not None and self._thread.is_alive():
            return
        hours = interval_hours or AUTO_BACKUP_INTERVAL_HOURS
        interval_seconds = max(60.0, float(hours) * 3600.0)
        self._stop_event.clear()

        def loop():
            self.backup_database()
            while not self._stop_event.wait(interval_seconds):
                self.backup_database()

        self._thread = threading.Thread(target=loop, name="auto-backup", daemon=True)
        self._thread.start()

    def stop_auto_backup(self):
        self._stop_event.set()


backup_manager = BackupManager()
