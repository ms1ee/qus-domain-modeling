"""Database backup, restore and periodic automatic backup."""
import datetime
import glob
import os
import sqlite3
import threading

from config.settings import BACKUP_INTERVAL_SECONDS, FILE_PATHS
from utils.database import db_manager, init_database
from utils.logger import log_error, log_system_event


class BackupManager:
    def __init__(self, backup_dir=None):
        self.backup_dir = backup_dir or FILE_PATHS["backup_dir"]

    @staticmethod
    def _copy_database(source_path, target_path):
        source = target = None
        try:
            source = sqlite3.connect(source_path)
            target = sqlite3.connect(target_path)
            source.backup(target)
        finally:
            for conn in (source, target):
                if conn is not None:
                    conn.close()

    def backup(self):
        """Create library_backup_YYYYmmdd_HHMMSS.db in data/backup. Returns the path or None."""
        try:
            os.makedirs(self.backup_dir, exist_ok=True)
            if not os.path.isfile(db_manager.db_path):
                log_error("BACKUP", f"database file not found: {db_manager.db_path}")
                return None
            base = datetime.datetime.now().strftime("library_backup_%Y%m%d_%H%M%S")
            target = os.path.join(self.backup_dir, base + ".db")
            counter = 1
            while os.path.exists(target):
                target = os.path.join(self.backup_dir, f"{base}_{counter}.db")
                counter += 1
            self._copy_database(db_manager.db_path, target)
            log_system_event("BACKUP", f"created {target}")
            return target
        except (sqlite3.Error, OSError) as exc:
            log_error("BACKUP", str(exc))
            return None

    def restore(self, backup_path):
        """Restore the database from a backup file. A safety backup is taken first. Returns bool."""
        try:
            if not backup_path or not os.path.isfile(backup_path):
                log_error("RESTORE", f"backup file not found: {backup_path}")
                return False
            self.backup()
            self._copy_database(backup_path, db_manager.db_path)
            init_database()
            log_system_event("RESTORE", f"restored from {backup_path}")
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("RESTORE", str(exc))
            return False

    def list_backups(self):
        pattern = os.path.join(self.backup_dir, "library_backup_*.db")
        return sorted(glob.glob(pattern))


class AutoBackupThread(threading.Thread):
    """Daemon thread that backs up the database at a fixed interval."""

    def __init__(self, interval=BACKUP_INTERVAL_SECONDS):
        super().__init__(name="auto-backup", daemon=True)
        self.interval = interval
        self._stop_event = threading.Event()

    def run(self):
        while not self._stop_event.wait(self.interval):
            backup_manager.backup()

    def stop(self):
        self._stop_event.set()


backup_manager = BackupManager()
