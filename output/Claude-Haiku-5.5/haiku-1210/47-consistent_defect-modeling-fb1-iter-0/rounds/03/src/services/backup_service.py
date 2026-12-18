"""Data backup, recovery and periodic automatic backups."""
import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_DIR, BACKUP_INTERVAL_HOURS
from services.common import current_actor, guarded
from utils.database import db_manager
from utils.logger import log_operation, log_system_event

SQLITE_HEADER = b"SQLite format 3\x00"


class BackupService:
    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None

    @staticmethod
    def _copy_database(source_path, target_path):
        source = sqlite3.connect(source_path)
        target = sqlite3.connect(target_path)
        try:
            source.backup(target)
        finally:
            target.close()
            source.close()

    @guarded("optional")
    def backup_database(self):
        """Create library_backup_YYYYmmdd_HHMMSS.db in data/backup. Returns the path or None."""
        os.makedirs(BACKUP_DIR, exist_ok=True)
        target = os.path.join(BACKUP_DIR, f"library_backup_{datetime.now():%Y%m%d_%H%M%S}.db")
        self._copy_database(db_manager.db_path, target)
        log_operation("data backup", current_actor(), f"backup written to {target}")
        return target

    @guarded("bool")
    def restore_database(self, backup_path):
        """Restore the live database from a SQLite backup file. A safety backup is made first."""
        if not backup_path or not os.path.isfile(backup_path):
            return False
        with open(backup_path, "rb") as handle:
            if handle.read(16) != SQLITE_HEADER:
                return False
        self.backup_database()
        self._copy_database(backup_path, db_manager.db_path)
        log_operation("data restore", current_actor(), f"restored database from {backup_path}")
        return True

    @guarded("list")
    def list_backups(self):
        return sorted(glob.glob(os.path.join(BACKUP_DIR, "library_backup_*.db")))

    def start_auto_backup(self, interval_hours=BACKUP_INTERVAL_HOURS):
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        seconds = max(60.0, interval_hours * 3600.0)

        def loop():
            while not self._stop_event.wait(seconds):
                self.backup_database()

        self._thread = threading.Thread(target=loop, name="auto-backup", daemon=True)
        self._thread.start()
        log_system_event("auto backup", f"scheduled every {interval_hours} hour(s)")

    def stop_auto_backup(self):
        self._stop_event.set()


backup_service = BackupService()
