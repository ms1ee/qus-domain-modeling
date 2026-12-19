"""Database backup, restore and periodic automatic backups."""
import datetime
import glob
import os
import sqlite3
import threading

from config.settings import BACKUP_INTERVAL_SECONDS, FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_operation


class BackupService:
    def __init__(self):
        self._timer = None
        self._interval = None
        self._lock = threading.Lock()

    @staticmethod
    def _copy_database(source_path, target_path):
        source = sqlite3.connect(source_path)
        try:
            target = sqlite3.connect(target_path)
            try:
                source.backup(target)
            finally:
                target.close()
        finally:
            source.close()

    def backup_database(self):
        """Create library_backup_<timestamp>.db in data/backup. Returns path or None."""
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            target = os.path.join(FILE_PATHS["backup_dir"], f"library_backup_{stamp}.db")
            self._copy_database(db_manager.db_path, target)
        except (OSError, sqlite3.Error) as exc:
            log_error("BACKUP", str(exc))
            return None
        log_operation("BACKUP", "system", f"backup created: {target}")
        return target

    def list_backups(self):
        return sorted(glob.glob(os.path.join(FILE_PATHS["backup_dir"], "library_backup_*.db")))

    @staticmethod
    def _validate_backup(path):
        conn = sqlite3.connect(path)
        try:
            row = conn.execute("PRAGMA quick_check").fetchone()
        finally:
            conn.close()
        if row is None or row[0] != "ok":
            raise sqlite3.DatabaseError("Backup file failed the integrity check.")

    def restore_database(self, backup_path):
        """Restore the database from a backup file. A safety backup is made first. Returns bool."""
        try:
            if not os.path.isfile(backup_path):
                raise FileNotFoundError(f"Backup file not found: {backup_path}")
            self._validate_backup(backup_path)
            self.backup_database()  # safety copy of the current database
            db_manager.close_all()
            self._copy_database(backup_path, db_manager.db_path)
        except (OSError, sqlite3.Error) as exc:
            log_error("RESTORE", str(exc))
            return False
        log_operation("RESTORE", "system", f"database restored from {backup_path}")
        return True

    # ----- periodic automatic backup ---------------------------------------
    def start_periodic_backup(self, interval_seconds=BACKUP_INTERVAL_SECONDS):
        with self._lock:
            self._interval = interval_seconds
            self._schedule()

    def _schedule(self):
        self._timer = threading.Timer(self._interval, self._run_scheduled)
        self._timer.daemon = True
        self._timer.start()

    def _run_scheduled(self):
        self.backup_database()
        with self._lock:
            if self._interval is not None:
                self._schedule()

    def stop_periodic_backup(self):
        with self._lock:
            self._interval = None
            if self._timer is not None:
                self._timer.cancel()
                self._timer = None


backup_service = BackupService()
