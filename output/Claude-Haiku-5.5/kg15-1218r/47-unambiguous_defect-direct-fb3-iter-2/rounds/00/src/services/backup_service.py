"""Database backup, recovery and periodic automatic backup."""
import datetime
import glob
import os
import sqlite3
import threading

from config import settings
from utils.database import db_manager, init_database
from utils.logger import log_error, log_system_event


class BackupService:
    """Creates library_backup_*.db copies in data/backup and restores them."""

    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None
        self._lock = threading.Lock()

    @property
    def backup_dir(self):
        return settings.FILE_PATHS["backup_dir"]

    @staticmethod
    def _copy_database(source_path, target_path):
        source = sqlite3.connect(source_path, timeout=10)
        try:
            target = sqlite3.connect(target_path, timeout=10)
            try:
                source.backup(target)
            finally:
                target.close()
        finally:
            source.close()

    def backup_database(self):
        """Create a timestamped backup. Returns the backup path or None on failure."""
        try:
            os.makedirs(self.backup_dir, exist_ok=True)
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            target = os.path.join(self.backup_dir, f"library_backup_{stamp}.db")
            self._copy_database(db_manager.db_path, target)
            log_system_event("backup", f"created {target}")
            return target
        except (sqlite3.Error, OSError) as exc:
            log_error("backup_database", str(exc))
            return None

    @staticmethod
    def _is_valid_backup(path):
        conn = None
        try:
            conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
            names = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            return {"user", "book"}.issubset(names)
        except sqlite3.Error as exc:
            log_error("validate_backup", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def restore_database(self, backup_file):
        """Restore the database from a backup file. Current data is saved first."""
        if not backup_file or not os.path.isfile(str(backup_file)):
            log_error("restore_database", f"backup not found: {backup_file}")
            return False
        if not self._is_valid_backup(str(backup_file)):
            return False
        safety_copy = self.backup_database()
        try:
            self._copy_database(str(backup_file), db_manager.db_path)
            db_manager.reset_pool()
            init_database(verbose=False)
        except (sqlite3.Error, OSError) as exc:
            log_error("restore_database", str(exc))
            return False
        log_system_event("restore", f"restored from {backup_file}; previous data saved to {safety_copy}")
        return True

    def list_backups(self):
        return sorted(glob.glob(os.path.join(self.backup_dir, "library_backup_*.db")))

    def is_periodic_running(self):
        return self._thread is not None and self._thread.is_alive()

    def start_periodic_backup(self, interval_hours=settings.AUTO_BACKUP_INTERVAL_HOURS):
        with self._lock:
            if self.is_periodic_running():
                return False
            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._loop, args=(interval_hours * 3600,),
                name="auto-backup", daemon=True)
            self._thread.start()
            log_system_event("auto_backup", f"started with interval {interval_hours} hour(s)")
            return True

    def _loop(self, seconds):
        while not self._stop_event.wait(seconds):
            self.backup_database()

    def stop_periodic_backup(self):
        self._stop_event.set()


backup_service = BackupService()
