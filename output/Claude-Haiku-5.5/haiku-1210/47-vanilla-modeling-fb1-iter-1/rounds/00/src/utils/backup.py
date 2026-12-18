"""Database backup, restore and periodic automatic backups."""
import datetime as dt
import glob
import os
import sqlite3
import threading

from config.settings import BACKUP_INTERVAL_SECONDS, FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_operation, log_system_event


class BackupManager:
    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None
        self._lock = threading.Lock()

    def _copy_database(self, source_path, target_path):
        src = sqlite3.connect(source_path, timeout=10)
        try:
            dst = sqlite3.connect(target_path, timeout=10)
            try:
                src.backup(dst)
            finally:
                dst.close()
        finally:
            src.close()

    def create_backup(self):
        """Create library_backup_<timestamp>.db in data/backup. Returns the path or None."""
        try:
            if not os.path.isfile(db_manager.db_path):
                raise FileNotFoundError(f"database file not found: {db_manager.db_path}")
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            dest = os.path.join(FILE_PATHS["backup_dir"], f"library_backup_{stamp}.db")
            self._copy_database(db_manager.db_path, dest)
            log_operation("BACKUP", "system", f"Backup created: {dest}")
            return dest
        except (OSError, sqlite3.Error) as exc:
            log_error("create_backup", str(exc))
            return None

    def list_backups(self):
        """Return backup files (.db and .sql) sorted by name."""
        try:
            directory = FILE_PATHS["backup_dir"]
            files = glob.glob(os.path.join(directory, "library_backup_*.db"))
            files += glob.glob(os.path.join(directory, "library_backup_*.sql"))
            return sorted(files)
        except OSError as exc:
            log_error("list_backups", str(exc))
            return []

    def _is_valid_backup(self, path):
        conn = None
        try:
            conn = sqlite3.connect(path, timeout=10)
            row = conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'user'"
            ).fetchone()
            return row is not None
        except sqlite3.Error:
            return False
        finally:
            if conn is not None:
                conn.close()

    def restore_backup(self, backup_path) -> bool:
        """Replace the current database with the given backup. Returns True on success."""
        try:
            if not backup_path or not os.path.isfile(backup_path):
                log_error("restore_backup", f"backup not found: {backup_path}")
                return False
            if not backup_path.lower().endswith(".db") or not self._is_valid_backup(backup_path):
                log_error("restore_backup", f"unsupported or invalid backup: {backup_path}")
                return False
            self.create_backup()  # safety snapshot of the current data
            db_manager.close_all()
            self._copy_database(backup_path, db_manager.db_path)
            log_operation("RESTORE", "system", f"Database restored from {backup_path}")
            return True
        except (OSError, sqlite3.Error) as exc:
            log_error("restore_backup", str(exc))
            return False

    def start_periodic_backup(self, interval_seconds=BACKUP_INTERVAL_SECONDS):
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._run_periodic,
                args=(interval_seconds,),
                name="periodic-backup",
                daemon=True,
            )
            self._thread.start()
        log_system_event("BACKUP_SCHEDULED", f"interval={interval_seconds}s")

    def _run_periodic(self, interval_seconds):
        while not self._stop_event.wait(interval_seconds):
            self.create_backup()

    def stop_periodic_backup(self):
        self._stop_event.set()


backup_manager = BackupManager()
