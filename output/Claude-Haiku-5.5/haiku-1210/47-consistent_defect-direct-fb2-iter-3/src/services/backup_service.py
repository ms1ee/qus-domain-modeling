"""Database backup, restore and periodic backup scheduling (data/backup)."""
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_INTERVAL_SECONDS, FILE_PATHS
from utils.database import DB_ERRORS, db_manager
from utils.logger import log_error, log_system_event

BACKUP_PREFIX = "library_backup_"
BACKUP_SUFFIXES = (".db", ".sql")


class BackupService:
    """Creates, lists and restores database backups, and runs periodic backups in a daemon thread."""

    def __init__(self):
        self._thread = None
        self._stop_event = threading.Event()

    @staticmethod
    def _copy_database(source, target):
        if not os.path.isfile(source):
            raise FileNotFoundError(f"Database file not found: {source}")
        source_conn = sqlite3.connect(source, timeout=10)
        target_conn = None
        try:
            target_conn = sqlite3.connect(target, timeout=10)
            source_conn.backup(target_conn)
        finally:
            if target_conn is not None:
                target_conn.close()
            source_conn.close()

    def backup_database(self):
        """Create a timestamped backup. Returns the backup path or None."""
        target = None
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            target = os.path.join(FILE_PATHS["backup_dir"], f"{BACKUP_PREFIX}{stamp}.db")
            self._copy_database(db_manager.db_path, target)
        except (DB_ERRORS + (sqlite3.Error,)) as exc:
            log_error("backup", str(exc))
            return None
        log_system_event("backup", f"backup created: {target}")
        return target

    def list_backups(self):
        folder = FILE_PATHS["backup_dir"]
        try:
            names = os.listdir(folder)
        except OSError:
            return []
        files = [os.path.join(folder, name) for name in names
                 if name.startswith(BACKUP_PREFIX) and name.endswith(BACKUP_SUFFIXES)]
        try:
            return sorted(files, key=os.path.getmtime, reverse=True)
        except OSError:
            return files

    @staticmethod
    def _is_valid_backup(path):
        conn = None
        try:
            conn = sqlite3.connect(path, timeout=10)
            row = conn.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'user'").fetchone()
            return row is not None
        except sqlite3.Error as exc:
            log_error("restore_validate", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def restore_database(self, backup_path):
        """Restore the database from a backup file. A safety backup of the current data is taken first."""
        path = (backup_path or "").strip()
        if not path or not os.path.isfile(path):
            log_error("restore", f"backup file not found: {path}")
            return False
        if not self._is_valid_backup(path):
            return False
        if self.backup_database() is None:
            log_error("restore", "safety backup failed; restore aborted")
            return False
        try:
            db_manager.reset_pool()
            self._copy_database(path, db_manager.db_path)
        except DB_ERRORS as exc:
            log_error("restore", str(exc))
            return False
        finally:
            db_manager.reset_pool()
        log_system_event("restore", f"database restored from {path}")
        return True

    def start_periodic_backup(self, interval_seconds=BACKUP_INTERVAL_SECONDS, run_immediately=True):
        if self._thread is not None and self._thread.is_alive():
            return False
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, args=(interval_seconds, run_immediately),
                                        name="periodic-backup", daemon=True)
        self._thread.start()
        log_system_event("backup_scheduler", f"periodic backup every {interval_seconds} seconds")
        return True

    def stop_periodic_backup(self):
        self._stop_event.set()

    def _run_loop(self, interval_seconds, run_immediately):
        if run_immediately:
            self._safe_backup()
        while not self._stop_event.wait(interval_seconds):
            self._safe_backup()

    def _safe_backup(self):
        try:
            self.backup_database()
        except Exception as exc:  # the scheduler must never terminate silently
            log_error("periodic_backup", repr(exc))


backup_service = BackupService()
