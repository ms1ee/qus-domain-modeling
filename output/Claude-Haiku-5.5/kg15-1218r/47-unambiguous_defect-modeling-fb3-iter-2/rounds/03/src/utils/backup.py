"""Database backup, restore and periodic automatic backup."""
import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import AUTO_BACKUP_INTERVAL_HOURS, FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_system_event


class BackupManager:
    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None

    @staticmethod
    def _copy_database(src_path, dest_path):
        src = sqlite3.connect(src_path)
        dst = None
        try:
            dst = sqlite3.connect(dest_path)
            src.backup(dst)
        finally:
            if dst is not None:
                dst.close()
            src.close()

    def create_backup(self):
        """Create library_backup_*.db in data/backup. Returns the path, or None on failure."""
        dest = None
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            name = f"library_backup_{datetime.now():%Y%m%d_%H%M%S_%f}.db"
            dest = os.path.join(FILE_PATHS["backup_dir"], name)
            self._copy_database(db_manager.db_path, dest)
        except (OSError, sqlite3.Error) as exc:
            log_error("create_backup", str(exc))
            return None
        log_system_event("BACKUP", f"created {dest}")
        return dest

    def list_backups(self):
        pattern = os.path.join(FILE_PATHS["backup_dir"], "library_backup_*.db")
        return sorted(glob.glob(pattern), reverse=True)

    def restore_backup(self, backup_path):
        """Restore the database from a backup file. Returns True on success."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("restore_backup", f"backup not found: {backup_path}")
            return False
        try:
            db_manager.close_pool()
            self.create_backup()  # safety copy of the current data
            self._copy_database(backup_path, db_manager.db_path)
        except (OSError, sqlite3.Error) as exc:
            log_error("restore_backup", str(exc))
            return False
        log_system_event("RESTORE", f"restored from {backup_path}")
        return True

    def start_auto_backup(self, interval_hours=AUTO_BACKUP_INTERVAL_HOURS):
        """Start a daemon thread that creates a backup periodically."""
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        interval = max(1, int(interval_hours)) * 3600

        def loop():
            while not self._stop_event.wait(interval):
                self.create_backup()

        self._thread = threading.Thread(target=loop, name="auto-backup", daemon=True)
        self._thread.start()

    def stop_auto_backup(self):
        self._stop_event.set()


backup_manager = BackupManager()
