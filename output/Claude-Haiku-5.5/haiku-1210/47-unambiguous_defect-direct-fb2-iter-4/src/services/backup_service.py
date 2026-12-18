"""Database backup, recovery and periodic automatic backup."""
import datetime
import glob
import os
import sqlite3
import threading

from config.settings import BACKUP_INTERVAL_HOURS, DB_TIMEOUT_SECONDS, FILE_PATHS, ensure_directories
from utils.database import db_manager, init_database
from utils.logger import log_error, log_operation, log_system_event

REQUIRED_TABLES = {"user", "book", "user_book"}


class BackupService:
    """Creates and restores SQLite backups stored in data/backup."""

    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None
        self._lock = threading.Lock()

    def backup_database(self):
        """Copy the live database to data/backup. Returns the backup path or None."""
        ensure_directories()
        source_path = db_manager.db_path
        if not os.path.isfile(source_path):
            log_error("BACKUP", "database file does not exist yet")
            return None
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        target = os.path.join(FILE_PATHS["backup_dir"], f"library_backup_{stamp}.db")
        src = None
        dst = None
        try:
            src = sqlite3.connect(source_path, timeout=DB_TIMEOUT_SECONDS)
            dst = sqlite3.connect(target)
            src.backup(dst)
        except (sqlite3.Error, OSError) as exc:
            log_error("BACKUP", str(exc))
            return None
        finally:
            for conn in (src, dst):
                if conn is not None:
                    conn.close()
        log_operation("BACKUP", "SYSTEM", f"backup created: {target}")
        return target

    def _is_valid_backup(self, path) -> bool:
        conn = None
        try:
            conn = sqlite3.connect(path, timeout=DB_TIMEOUT_SECONDS)
            names = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            return REQUIRED_TABLES.issubset(names)
        except sqlite3.Error as exc:
            log_error("RESTORE", f"invalid backup file: {exc}")
            return False
        finally:
            if conn is not None:
                conn.close()

    def restore_database(self, backup_path) -> bool:
        """Replace the live database with the given backup file."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("RESTORE", f"backup file not found: {backup_path}")
            return False
        if not self._is_valid_backup(backup_path):
            return False
        self.backup_database()  # safety copy of the current data
        src = None
        dst = None
        try:
            db_manager.close_all()
            src = sqlite3.connect(backup_path, timeout=DB_TIMEOUT_SECONDS)
            dst = sqlite3.connect(db_manager.db_path, timeout=DB_TIMEOUT_SECONDS)
            src.backup(dst)
        except (sqlite3.Error, OSError) as exc:
            log_error("RESTORE", str(exc))
            return False
        finally:
            for conn in (src, dst):
                if conn is not None:
                    conn.close()
        init_database()
        log_operation("RESTORE", "SYSTEM", f"database restored from {backup_path}")
        return True

    def list_backups(self) -> list:
        ensure_directories()
        pattern = os.path.join(FILE_PATHS["backup_dir"], "library_backup_*.db")
        return sorted(glob.glob(pattern))

    def start_periodic_backup(self, interval_hours=BACKUP_INTERVAL_HOURS):
        """Start a daemon thread that performs a backup every interval_hours."""
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return self._thread
            self._stop_event.clear()
            interval_seconds = max(float(interval_hours), 0.001) * 3600

            def _loop():
                while not self._stop_event.wait(interval_seconds):
                    self.backup_database()

            self._thread = threading.Thread(target=_loop, name="periodic-backup", daemon=True)
            self._thread.start()
            log_system_event("BACKUP_SCHEDULE", f"periodic backup every {interval_hours} hour(s)")
            return self._thread

    def stop_periodic_backup(self):
        self._stop_event.set()


backup_service = BackupService()
