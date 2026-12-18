"""Data backup, restore and periodic automatic backups."""
import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_INTERVAL_HOURS, FILE_PATHS, ensure_directories
from utils.database import DatabaseOperationError, db_manager
from utils.logger import log_error, log_operation
from utils.validators import clean_text


class BackupService:
    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None
        self._thread_lock = threading.Lock()

    def create_backup(self):
        """Create a consistent copy of the database in data/backup. Returns the path or None."""
        try:
            ensure_directories()
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            path = os.path.join(FILE_PATHS["backup_dir"], f"library_backup_{stamp}.db")
            dest = sqlite3.connect(path)
            try:
                with db_manager.lock:
                    with db_manager.connection() as conn:
                        conn.backup(dest)
            finally:
                dest.close()
            log_operation("BACKUP_CREATE", "system", f"Backup created: {path}")
            return path
        except (sqlite3.Error, OSError, DatabaseOperationError) as exc:
            log_error("backup", f"Backup failed: {exc}")
            print(f"  [FAILED] Backup could not be created: {exc}")
            return None

    def list_backups(self) -> list:
        pattern = os.path.join(FILE_PATHS["backup_dir"], "library_backup_*.db")
        try:
            return sorted(glob.glob(pattern), reverse=True)
        except OSError:
            return []

    def restore_backup(self, backup_path):
        """Replace the current database with the contents of a backup file."""
        path = clean_text(backup_path)
        if path is None or not os.path.isfile(path):
            return False, "Backup file not found."
        path = os.path.abspath(path)
        try:
            src = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
            try:
                check = src.execute("PRAGMA quick_check").fetchone()[0]
                if check != "ok":
                    return False, "The backup file is corrupted and cannot be restored."
                tables = {row[0] for row in src.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
                if not {"user", "book", "user_book"}.issubset(tables):
                    return False, "The selected file is not a valid library backup."
                with db_manager.lock:
                    with db_manager.connection() as conn:
                        src.backup(conn)
            finally:
                src.close()
        except PermissionError:
            return False, "Permission denied while reading the backup file."
        except FileNotFoundError:
            return False, "Backup file not found."
        except sqlite3.Error as exc:
            log_error("restore", str(exc))
            return False, "The file could not be read as a database backup."
        except (OSError, DatabaseOperationError) as exc:
            log_error("restore", str(exc))
            return False, f"Restore failed: {exc}"
        log_operation("BACKUP_RESTORE", "system", f"Database restored from {path}")
        return True, "Database restored successfully from the backup."

    def start_periodic_backup(self, interval_hours=BACKUP_INTERVAL_HOURS) -> bool:
        with self._thread_lock:
            if self._thread is not None and self._thread.is_alive():
                return True
            self._stop_event.clear()
            interval = max(1.0, float(interval_hours)) * 3600
            self._thread = threading.Thread(
                target=self._run_periodic, args=(interval,), name="backup-scheduler", daemon=True)
            self._thread.start()
        return True

    def _run_periodic(self, interval):
        while not self._stop_event.wait(interval):
            self.create_backup()

    def stop_periodic_backup(self):
        self._stop_event.set()


backup_service = BackupService()
