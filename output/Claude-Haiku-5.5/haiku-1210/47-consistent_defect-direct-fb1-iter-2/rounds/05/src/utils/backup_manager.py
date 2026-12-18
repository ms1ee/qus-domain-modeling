"""Database backup, restore and periodic automatic backup."""
import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_INTERVAL_HOURS, FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_system_event


class BackupManager:
    """Creates and restores SQLite backups stored in data/backup."""

    def __init__(self):
        self._thread = None
        self._stop = threading.Event()

    def create_backup(self):
        """Create library_backup_YYYYMMDD_HHMMSS.db. Returns the path or None."""
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            path = os.path.join(FILE_PATHS["backup_dir"], f"library_backup_{stamp}.db")
            source = sqlite3.connect(db_manager.db_path, timeout=10)
            try:
                target = sqlite3.connect(path)
                try:
                    source.backup(target)
                finally:
                    target.close()
            finally:
                source.close()
            log_system_event("BACKUP", f"created {path}")
            return path
        except (OSError, sqlite3.Error) as exc:
            log_error("backup", str(exc))
            return None

    def list_backups(self):
        """Return backup file paths, newest first."""
        pattern = os.path.join(FILE_PATHS["backup_dir"], "library_backup_*.db")
        return sorted(glob.glob(pattern), reverse=True)

    def restore_backup(self, path):
        """Restore the database from a backup file. Returns True on success."""
        if not path or not os.path.isfile(path):
            print("Backup file not found.")
            return False
        try:
            check = sqlite3.connect(path)
            try:
                integrity = check.execute("PRAGMA integrity_check").fetchone()[0]
            finally:
                check.close()
            if integrity != "ok":
                print("The backup file failed the integrity check and was not restored.")
                return False
            self.create_backup()  # safety copy of the current data
            db_manager.close_all()
            source = sqlite3.connect(path)
            try:
                target = sqlite3.connect(db_manager.db_path)
                try:
                    source.backup(target)
                finally:
                    target.close()
            finally:
                source.close()
            db_manager.ensure_schema()
            log_system_event("RESTORE", f"restored database from {path}")
            return True
        except (OSError, sqlite3.Error) as exc:
            log_error("restore", str(exc))
            print("Restore failed; see logs/system.log for details.")
            return False

    def start_periodic_backup(self, interval_hours=BACKUP_INTERVAL_HOURS):
        """Start a daemon thread that creates backups at a fixed interval."""
        if self._thread is not None and self._thread.is_alive():
            return
        interval_seconds = max(1, float(interval_hours) * 3600)

        def loop():
            while not self._stop.wait(interval_seconds):
                self.create_backup()

        self._thread = threading.Thread(target=loop, name="periodic-backup", daemon=True)
        self._thread.start()
        log_system_event("BACKUP", f"periodic backup every {interval_hours} hour(s)")

    def stop_periodic_backup(self):
        self._stop.set()


backup_manager = BackupManager()
