"""Database backup, restore and periodic automatic backups."""
import glob
import os
import shutil
import sqlite3
import threading
from datetime import datetime

from config.settings import AUTO_BACKUP_INTERVAL_HOURS, FILE_PATHS, ensure_directories
from utils.database import db_manager, init_database
from utils.logger import log_error, log_operation

REQUIRED_TABLES = ("user", "book", "user_book")


class BackupService:
    def __init__(self):
        self._timer = None
        self._interval = None
        self._lock = threading.Lock()

    def _copy_database(self, source, dest):
        src = sqlite3.connect(source, timeout=10)
        try:
            dst = sqlite3.connect(dest)
            try:
                src.backup(dst)
            finally:
                dst.close()
        finally:
            src.close()

    def backup_database(self):
        """Create library_backup_<timestamp>.db in data/backup. Returns the path or None."""
        try:
            ensure_directories()
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            dest = os.path.join(FILE_PATHS["backup_dir"], f"library_backup_{stamp}.db")
            self._copy_database(db_manager.db_path, dest)
            log_operation("BACKUP", None, f"created {dest}")
            return dest
        except (sqlite3.Error, OSError) as exc:
            log_error("backup", str(exc))
            print(f"Backup failed: {exc}")
            return None

    def list_backups(self):
        pattern = os.path.join(FILE_PATHS["backup_dir"], "library_backup_*.db")
        return sorted(glob.glob(pattern), reverse=True)

    def _is_valid_backup(self, path):
        try:
            conn = sqlite3.connect(path)
            try:
                names = {row[0] for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'")}
            finally:
                conn.close()
        except sqlite3.Error:
            return False
        return all(table in names for table in REQUIRED_TABLES)

    def restore_database(self, backup_path):
        """Restore the database from a backup file. Returns True on success."""
        try:
            if not backup_path or not os.path.isfile(backup_path):
                raise FileNotFoundError(f"Backup file not found: {backup_path}")
            if not self._is_valid_backup(backup_path):
                print("The selected file is not a valid library backup.")
                return False
            safety = self.backup_database()
            if safety:
                print(f"Current database saved to {safety} before restoring.")
            db_manager.close_all()
            self._copy_database(backup_path, db_manager.db_path)
            init_database()
            log_operation("RESTORE", None, f"restored from {backup_path}")
            return True
        except FileNotFoundError as exc:
            log_error("restore", str(exc))
            print("Restore failed: backup file not found.")
        except PermissionError as exc:
            log_error("restore", str(exc))
            print("Restore failed: permission denied.")
        except (sqlite3.Error, OSError) as exc:
            log_error("restore", str(exc))
            print(f"Restore failed: {exc}")
        return False

    # ----- periodic backups ------------------------------------------------
    def start_periodic_backup(self, interval_hours=AUTO_BACKUP_INTERVAL_HOURS):
        with self._lock:
            self._interval = interval_hours * 3600
            self._schedule()
        log_operation("BACKUP_SCHEDULE", None, f"every {interval_hours} hour(s)")

    def _schedule(self):
        self._timer = threading.Timer(self._interval, self._tick)
        self._timer.daemon = True
        self._timer.start()

    def _tick(self):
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
