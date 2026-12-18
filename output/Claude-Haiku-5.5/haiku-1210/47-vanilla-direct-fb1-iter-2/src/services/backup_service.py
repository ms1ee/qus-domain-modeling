"""Database backup, restore and periodic automatic backup."""
import datetime
import glob
import os
import sqlite3
import threading

from config.settings import AUTO_BACKUP_INTERVAL_HOURS, FILE_PATHS
from utils.database import db_manager, init_database
from utils.logger import log_error, log_operation, log_system_event


class BackupService:
    """Creates and restores SQLite backups in data/backup."""

    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None

    def backup_database(self):
        """Create a timestamped backup file. Returns the path or None on failure."""
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            destination = os.path.join(FILE_PATHS["backup_dir"], f"library_backup_{stamp}.db")
            source = sqlite3.connect(db_manager.db_path, timeout=10)
            try:
                target = sqlite3.connect(destination)
                try:
                    source.backup(target)
                finally:
                    target.close()
            finally:
                source.close()
        except (sqlite3.Error, OSError) as exc:
            log_error("backup_database", str(exc))
            return None
        log_operation("backup", None, f"backup created: {destination}")
        return destination

    def list_backups(self) -> list:
        pattern = os.path.join(FILE_PATHS["backup_dir"], "library_backup_*.db")
        return sorted(glob.glob(pattern))

    def restore_database(self, backup_path) -> bool:
        """Replace the live database with the given backup. Returns True on success."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("restore_database", f"backup file not found: {backup_path}")
            return False
        try:
            check = sqlite3.connect(backup_path, timeout=5)
            try:
                integrity = check.execute("PRAGMA integrity_check").fetchone()[0]
                has_user = check.execute(
                    "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name='user'").fetchone()[0]
            finally:
                check.close()
        except (sqlite3.Error, OSError) as exc:
            log_error("restore_database", f"invalid backup: {exc}")
            return False
        if integrity != "ok" or not has_user:
            log_error("restore_database", "backup failed integrity or structure check")
            return False

        self.backup_database()  # safety copy of the current database
        try:
            db_manager.close_all()
            source = sqlite3.connect(backup_path, timeout=10)
            try:
                target = sqlite3.connect(db_manager.db_path, timeout=10)
                try:
                    source.backup(target)
                finally:
                    target.close()
            finally:
                source.close()
        except (sqlite3.Error, OSError) as exc:
            log_error("restore_database", str(exc))
            return False
        init_database()
        log_operation("restore", None, f"database restored from {backup_path}")
        return True

    def _loop(self, interval_seconds):
        while not self._stop_event.wait(interval_seconds):
            self.backup_database()

    def start_auto_backup(self, interval_hours=AUTO_BACKUP_INTERVAL_HOURS) -> bool:
        """Start a daemon thread that performs a backup every interval_hours."""
        if self._thread is not None and self._thread.is_alive():
            return False
        seconds = max(1, int(interval_hours)) * 3600
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._loop, args=(seconds,),
                                        name="auto-backup", daemon=True)
        self._thread.start()
        log_system_event("auto_backup", f"automatic backup every {interval_hours} hour(s)")
        return True

    def stop_auto_backup(self) -> None:
        self._stop_event.set()


backup_service = BackupService()
