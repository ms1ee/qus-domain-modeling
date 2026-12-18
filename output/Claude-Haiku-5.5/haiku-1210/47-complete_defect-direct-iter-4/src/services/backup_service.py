"""Database backup, restore and periodic automatic backup."""
import glob
import os
import sqlite3
import threading
from datetime import datetime

from config import settings
from utils.database import db_manager
from utils.logger import log_error, log_system_event


class BackupService:

    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None
        self._thread_lock = threading.Lock()

    @staticmethod
    def _copy_database(src_path, dst_path):
        """Copy a SQLite database using the online backup API."""
        src = None
        dst = None
        try:
            src = sqlite3.connect(src_path, timeout=settings.DB_TIMEOUT_SECONDS)
            dst = sqlite3.connect(dst_path, timeout=settings.DB_TIMEOUT_SECONDS)
            src.backup(dst)
        finally:
            if dst is not None:
                dst.close()
            if src is not None:
                src.close()

    def backup_database(self):
        """Create a timestamped backup. Returns the backup path, or None on failure."""
        try:
            backup_dir = settings.FILE_PATHS["backup_dir"]
            os.makedirs(backup_dir, exist_ok=True)
            if not os.path.isfile(db_manager.db_path):
                log_error("backup", "database file does not exist yet")
                return None
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            dest = os.path.join(backup_dir, f"library_backup_{stamp}.db")
            counter = 1
            while os.path.exists(dest):
                dest = os.path.join(backup_dir, f"library_backup_{stamp}_{counter}.db")
                counter += 1
            self._copy_database(db_manager.db_path, dest)
            log_system_event("backup", f"created {dest}")
            return dest
        except (OSError, sqlite3.Error) as exc:
            log_error("backup", str(exc))
            return None

    def list_backups(self):
        """Return backup file paths sorted by name (oldest first)."""
        pattern = os.path.join(settings.FILE_PATHS["backup_dir"], "library_backup_*.db")
        try:
            return sorted(glob.glob(pattern))
        except OSError as exc:
            log_error("backup_list", str(exc))
            return []

    def restore_database(self, backup_path):
        """Restore the database from a backup file. Returns (bool, message)."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("restore", f"backup file not found: {backup_path}")
            return False, "Backup file not found."
        try:
            check = sqlite3.connect(backup_path, timeout=settings.DB_TIMEOUT_SECONDS)
            try:
                tables = {row[0] for row in check.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()}
            finally:
                check.close()
        except sqlite3.Error as exc:
            log_error("restore", f"invalid backup file: {exc}")
            return False, "The selected file is not a valid database backup."
        if "user" not in tables or "book" not in tables:
            return False, "The backup does not contain the library tables."
        safety = self.backup_database()
        try:
            db_manager.close_all()
            self._copy_database(backup_path, db_manager.db_path)
        except (OSError, sqlite3.Error) as exc:
            log_error("restore", str(exc))
            return False, "Restore failed. The database may be unchanged; check the logs."
        log_system_event("restore", f"restored from {backup_path}; safety copy={safety}")
        return True, "Database restored successfully."

    def start_periodic_backup(self, interval_seconds=settings.AUTO_BACKUP_INTERVAL_SECONDS):
        """Start a background thread that backs up the database periodically."""
        with self._thread_lock:
            if self._thread is not None and self._thread.is_alive():
                return False
            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._run_periodic, args=(interval_seconds,),
                name="auto-backup", daemon=True)
            self._thread.start()
            log_system_event("auto_backup", f"periodic backup every {interval_seconds}s")
            return True

    def _run_periodic(self, interval_seconds):
        while not self._stop_event.wait(interval_seconds):
            self.backup_database()

    def stop_periodic_backup(self):
        self._stop_event.set()


backup_service = BackupService()
