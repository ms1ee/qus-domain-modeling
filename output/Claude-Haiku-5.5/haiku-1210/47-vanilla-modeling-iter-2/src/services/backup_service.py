"""Database backup, recovery and periodic automatic backup."""
import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_DIR, BACKUP_INTERVAL_SECONDS
from utils.database import db_manager
from utils.logger import log_error, log_operation

SQLITE_HEADER = b"SQLite format 3\x00"


class BackupService:
    def __init__(self, backup_dir=BACKUP_DIR):
        self.backup_dir = backup_dir
        self._stop_event = threading.Event()
        self._thread = None

    @staticmethod
    def _copy_database(source, target):
        src = sqlite3.connect(source)
        dst = sqlite3.connect(target)
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()

    def backup_database(self):
        """Create library_backup_<timestamp>.db in data/backup. Returns the path or None."""
        try:
            os.makedirs(self.backup_dir, exist_ok=True)
            if not os.path.exists(db_manager.db_path):
                log_error("backup", "database file does not exist yet")
                return None
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            target = os.path.join(self.backup_dir, f"library_backup_{stamp}.db")
            self._copy_database(db_manager.db_path, target)
            log_operation("backup", "system", f"backup created: {target}")
            return target
        except (OSError, sqlite3.Error) as exc:
            log_error("backup", str(exc))
            return None

    def list_backups(self):
        return sorted(glob.glob(os.path.join(self.backup_dir, "library_backup_*.db")))

    def restore_database(self, backup_path):
        """Restore the live database from a backup file. Returns True on success."""
        try:
            if not backup_path or not os.path.isfile(backup_path):
                log_error("restore", f"backup file not found: {backup_path}")
                return False
            with open(backup_path, "rb") as handle:
                if handle.read(len(SQLITE_HEADER)) != SQLITE_HEADER:
                    log_error("restore", "file is not a valid SQLite backup")
                    return False
            self.backup_database()  # safety copy of the current data
            db_manager.reset_pool()
            self._copy_database(backup_path, db_manager.db_path)
            db_manager.reset_pool()
            log_operation("restore", "system", f"database restored from {backup_path}")
            return True
        except (OSError, sqlite3.Error) as exc:
            log_error("restore", str(exc))
            return False

    def start_periodic_backup(self, interval_seconds=BACKUP_INTERVAL_SECONDS):
        if self._thread is not None and self._thread.is_alive():
            return

        def loop():
            while not self._stop_event.wait(interval_seconds):
                self.backup_database()

        self._thread = threading.Thread(target=loop, name="periodic-backup", daemon=True)
        self._thread.start()

    def stop_periodic_backup(self):
        self._stop_event.set()


backup_service = BackupService()
