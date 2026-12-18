"""Data backup, recovery and periodic automatic backups."""
import datetime
import glob
import os
import sqlite3
import threading

from config.settings import BACKUP_INTERVAL_HOURS, FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_system_event

REQUIRED_TABLES = ("user", "book", "user_book")


class BackupService:
    def __init__(self):
        self._thread = None
        self._stop_event = threading.Event()
        self._lock = threading.Lock()

    @staticmethod
    def _copy_database(src_path, dst_path):
        if not os.path.isfile(src_path):
            raise FileNotFoundError(f"Database file not found: {src_path}")
        src = sqlite3.connect(src_path, timeout=10)
        dst = None
        try:
            dst = sqlite3.connect(dst_path, timeout=10)
            src.backup(dst)
        finally:
            if dst is not None:
                dst.close()
            src.close()

    def backup_database(self):
        """Create library_backup_*.db in data/backup. Returns the path or None."""
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            dest = os.path.join(FILE_PATHS["backup_dir"], f"library_backup_{stamp}.db")
            self._copy_database(db_manager.db_path, dest)
            log_system_event("backup created", dest)
            return dest
        except (OSError, sqlite3.Error) as exc:
            log_error("backup", str(exc))
            return None

    def list_backups(self):
        pattern = os.path.join(FILE_PATHS["backup_dir"], "library_backup_*.db")
        return sorted(glob.glob(pattern))

    @staticmethod
    def _is_valid_backup(path):
        conn = None
        try:
            conn = sqlite3.connect(path, timeout=10)
            rows = conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
            names = {r[0] for r in rows}
            return all(t in names for t in REQUIRED_TABLES)
        except sqlite3.Error:
            return False
        finally:
            if conn is not None:
                conn.close()

    def restore_database(self, backup_path):
        """Restore the live database from a backup file. Returns True on success."""
        try:
            if not backup_path or not os.path.isfile(backup_path):
                raise FileNotFoundError(f"Backup file not found: {backup_path}")
            if not self._is_valid_backup(backup_path):
                log_error("restore", f"invalid backup file: {backup_path}")
                return False
            self.backup_database()  # safety copy of the current data
            db_manager.close_all()
            self._copy_database(backup_path, db_manager.db_path)
            db_manager.close_all()
            log_system_event("database restored", backup_path)
            return True
        except (OSError, sqlite3.Error) as exc:
            log_error("restore", str(exc))
            return False

    def start_periodic_backup(self, interval_hours=BACKUP_INTERVAL_HOURS):
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._run_periodic, args=(interval_hours * 3600,),
                daemon=True, name="periodic-backup")
            self._thread.start()

    def _run_periodic(self, interval_seconds):
        while not self._stop_event.wait(interval_seconds):
            self.backup_database()

    def stop_periodic_backup(self):
        self._stop_event.set()


backup_service = BackupService()
